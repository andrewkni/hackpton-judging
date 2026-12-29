"""Build an editable judging handoff without depending on a running API after download."""
import re
from copy import deepcopy
from dataclasses import dataclass
from datetime import datetime, timezone
from io import BytesIO
from pathlib import Path
from urllib.parse import urlsplit
from uuid import UUID
from xml.etree import ElementTree as ET
from zipfile import ZIP_DEFLATED, ZipFile

from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
from openpyxl.formula.translate import Translator
from openpyxl.utils import column_index_from_string, get_column_letter as col
from sqlalchemy import Connection, select
from sqlalchemy.orm import Session

from models.judge import Judge
from models.live import LiveBatch
from models.team import Team
from models.venue import Building, Event, Room, VenueTable
from routers.venues import require_event

TEMPLATE = Path(__file__).parent / "templates" / "judging_backup.xlsx"
XML = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
PACKAGE = "{http://schemas.openxmlformats.org/package/2006/relationships}"


@dataclass
class Snapshot:
    created: datetime
    event: Event
    buildings: dict[UUID, str]
    teams: list[Team]
    judges: list[Judge]
    batches: list[LiveBatch]
    venue: list[tuple[int, UUID]]


def read_snapshot(session: Session, event_id: UUID) -> Snapshot:
    # Eager relationships load visits, locations and sponsors in the same snapshot.
    # Release the transaction before rendering the potentially large score matrix.
    with session.begin():
        # A caller managing an outer transaction owns its isolation level.
        bind = session.get_bind()
        if not isinstance(bind, Connection) or not bind.in_transaction():
            session.connection(execution_options={"isolation_level": "REPEATABLE READ"})
        created = datetime.now(timezone.utc)
        event = require_event(session, event_id)
        buildings = dict(session.execute(select(Building.id, Building.name)
                                        .where(Building.event_id == event_id)).all())
        teams = session.scalars(select(Team).where(Team.event_id == event_id)
                                .order_by(Team.table_number, Team.team_number)).all()
        judges = session.scalars(select(Judge).where(Judge.event_id == event_id)
                                 .order_by(Judge.name, Judge.id)).all()
        batches = session.scalars(select(LiveBatch).where(LiveBatch.event_id == event_id)
                                  .order_by(LiveBatch.assigned_at, LiveBatch.id)).all()
        venue = session.execute(select(VenueTable.table_number, Room.building_id)
                                .join(Room, Room.id == VenueTable.room_id)
                                .where(VenueTable.event_id == event_id)
                                .order_by(VenueTable.table_number)).tuples().all()
        session.expunge_all()
        return Snapshot(created, event, buildings, teams, judges, batches, list(venue))


class Formula(str):
    """Only exporter-generated expressions may become formulas."""


def set_row(row, **values):
    """Fill the template's input cells, keeping all style IDs and treating text literally."""
    number = row.get("r")
    cells = {cell.get("r")[:-len(number)]: cell for cell in row}
    for column, value in values.items():
        if value is None:
            continue
        cell = cells.get(column)
        if cell is None:
            cell = ET.SubElement(row, XML + "c", r=column + number)
            row[:] = sorted(row, key=lambda c: column_index_from_string(c.get("r")[:-len(number)]))
        del cell[:]
        if isinstance(value, Formula):
            cell.attrib.pop("t", None)
            ET.SubElement(cell, XML + "f").text = value
        elif isinstance(value, int):
            cell.set("t", "n")
            ET.SubElement(cell, XML + "v").text = str(value)
        else:
            cell.set("t", "inlineStr")
            inline = ET.SubElement(cell, XML + "is")
            text = ET.SubElement(inline, XML + "t")
            text.set("{http://www.w3.org/XML/1998/namespace}space", "preserve")
            text.text = ILLEGAL_CHARACTERS_RE.sub("", value)[:32767]


def copy_row(source, number):
    row = deepcopy(source)
    row.set("r", str(number))
    for cell in row:
        old = cell.get("r")
        new = re.sub(r"\d+$", str(number), old)
        cell.set("r", new)
        formula = cell.find(XML + "f")
        if formula is not None:
            formula.text = Translator("=" + formula.text, origin=old).translate_formula(new)[1:]
    return row


def extend_rows(sheet, end, example):
    data = sheet.find(XML + "sheetData")
    rows = {int(row.get("r")): row for row in data}
    for number in range(max(rows) + 1, end + 1):
        rows[number] = copy_row(rows[example], number)
        data.append(rows[number])
    return rows


def building_ranges(snapshot):
    # A building may have several disjoint runs separated by another building.
    runs = []
    for table, building in snapshot.venue:
        if not runs or runs[-1][0] != building:
            runs.append([building, table, table])
        else:
            runs[-1][2] = table
    return [(snapshot.buildings[b], lo, hi) for b, lo, hi in runs]


def populate_roster(snapshot, devpost, settings):
    count = sum(max(1, len(team.sponsors)) for team in snapshot.teams)
    projects = extend_rows(devpost, count + 1, 2)
    roster = extend_rows(settings, max(len(snapshot.judges), len(snapshot.teams)) + 2, 4)
    # The original formula numbers unique submission URLs in sorted order.
    # Use its existing K:L overrides when the venue assignment differs.
    urls = {t.id: t.devpost_url or f"#team-{t.team_number:06d}" for t in snapshot.teams}
    defaults = {url: n for n, url in enumerate(sorted(urls.values(), key=str.casefold), 1)}
    links = ET.Element(XML + "hyperlinks")
    relationships = []
    index = 2
    override = 3
    for team in snapshot.teams:
        url = ILLEGAL_CHARACTERS_RE.sub("", team.devpost_url or "").strip()
        try:
            parsed = urlsplit(url)
            if parsed.scheme not in ("https", "http") or not parsed.hostname:
                url = ""
        except ValueError:
            url = ""
        if url:
            relationships.append(url)
        for prize in team.sponsors or [None]:
            set_row(projects[index], A=prize, B=team.project_name, C=url or None, D="Submitted (Gallery/Visible)",
                    J=team.description, Z=team.main_track)
            if url:
                for column in "BCD":
                    link = ET.SubElement(links, XML + "hyperlink", ref=f"{column}{index}")
                    link.set(f"{{{REL}}}id", f"project{len(relationships)}")
            else:
                # The source status has link styling even when there is no submission.
                status = projects[index].find(f"{XML}c[@r='D{index}']")
                status.attrib.pop("s", None)
            index += 1
        if team.table_number is not None and (team.table_override or team.table_number != defaults[urls[team.id]]):
            set_row(roster[override], K=team.project_name, L=team.table_number)
            override += 1
    labels = {}
    used = set()
    for i, judge in enumerate(snapshot.judges, 3):
        name = judge.name
        while name.casefold() in used:
            name += f" ({i - 2})"
        used.add(name.casefold())
        labels[judge.id] = name
        set_row(roster[i], G=name, I=judge.email)
    if relationships:
        devpost.insert(list(devpost).index(devpost.find(XML + "drawing")), links)
    return labels, relationships


def dispatch_dropdowns(sheet, first, last, teams, judges):
    # Rebuild the copied template's fragmented validation ranges. Each pick
    # must refer to the same dispatch row, including after building inserts.
    rules = sheet.find(XML + "dataValidations")
    rules.clear()

    def dropdown(cells, source):
        rule = ET.SubElement(rules, XML + "dataValidation", type="list", sqref=cells,
                             allowBlank="1", showErrorMessage="1")
        ET.SubElement(rule, XML + "formula1").text = source

    settings = "'(EDIT) TableJudge Settings'!"
    dropdown(f"B{first}:B{last}", f"{settings}$G$3:$G${judges}")
    dropdown(f"D{first}:H{last}", f"{settings}$B$3:$B${teams}")
    dropdown(f"I{first}:K{last}", f"$D{first}:$H{first}")
    rules.set("count", str(len(rules)))


def project_link(target, label):
    return Formula(f'IF({target}="","",HYPERLINK({target},{label}))')


def populate_dispatch(sheet, snapshot, labels, runs, batches):
    data = sheet.find(XML + "sheetData")
    rows = extend_rows(sheet, len(batches) + 7, 9)
    extra = max(0, len(runs) - 4)
    if extra:
        # Preserve the same log layout beneath any additional building rows.
        for number in range(max(rows), 6, -1):
            row = rows[number]
            row.set("r", str(number + extra))
            for cell in row:
                cell.set("r", re.sub(r"\d+$", str(number + extra), cell.get("r")))
        for number in range(7, 7 + extra):
            data.insert(number - 1, copy_row(rows[6], number))
        for node in sheet.iter():
            for key in ("ref", "sqref", "topLeftCell", "activeCell"):
                if key in node.attrib:
                    node.set(key, shift_log(node.get(key), extra))
            if node.tag == XML + "pane":
                node.set("ySplit", str(7 + extra))
            if node.tag in (XML + "formula", XML + "formula1") and "Settings" not in node.text:
                node.text = shift_log(node.text, extra)
        for number in range(8, max(rows) + 1):
            for formula in rows[number].iter(XML + "f"):
                formula.text = shift_log(formula.text, extra)
    for i, (building, lo, hi) in enumerate(runs, 2):
        set_row(data[i], B=building, C=lo, D=hi)

    tables = {team.id: team.table_number for team in snapshot.teams}
    for i, batch in enumerate(batches, 8):
        # A first pick immediately scores the row in the manual spreadsheet.
        # Pending rows therefore contain assignments but no draft picks.
        assigned = {}
        picks = {}
        absent = []
        for visit in batch.visits:
            table = tables[visit.team_id]
            if visit.outcome == "absent":
                absent.append(str(table))
            assigned["DEFGH"[visit.position - 1]] = table
            if batch.state == "submitted" and visit.rank:
                picks["IJK"[visit.rank - 1]] = table
        notes = [batch.notes]
        if absent:
            notes.append(", ".join(absent) + " absent")
        set_row(rows[i], B=labels[batch.judge_id], M="\n".join(filter(None, notes)), **assigned, **picks)


def shift_log(text, extra):
    return re.sub(r"([A-Z]+\$?)(\d+)", lambda m: m[1] + str(int(m[2]) + extra)
                  if int(m[2]) >= 7 else m[0], text)


def project_formulas(snapshot, sheets):
    """Expand the original SORTN / QUERY results into references to the opt-in rows."""
    dev = "'(EDIT) Devpost Project Opt-in E'!"
    settings = "'(EDIT) TableJudge Settings'!"
    roster = extend_rows(sheets[3], len(snapshot.teams) + 2, 4)
    row = 2
    categories = []
    filters = {"All projects"}
    helpers = extend_rows(sheets[18], len(snapshot.teams) + 2, 2)
    limit = max(100, len(snapshot.teams) + 2)
    for i, team in enumerate(snapshot.teams, 3):
        url = f"{dev}C{row}"
        title = f"{dev}B{row}"
        # A team registered without a URL links back to its local project row.
        set_row(helpers[i], L=Formula(f'IF({url}="","#{title}",{url})'))
        target = f"'Dispatch Calc'!L{i}"
        default = team.table_number if team.table_number is not None else '""'
        set_row(roster[i], A=Formula(f'IFERROR(VLOOKUP({title},K$3:L${limit},2,FALSE),{default})'),
                B=Formula(f'IF(A{i}="","",A{i})'), C=project_link(target, title), D=project_link(url, url))
        if team.main_track:
            filters.add("Track: " + team.main_track)
        for offset, prize in enumerate(team.sponsors):
            filters.add(prize)
            categories.append((prize, row + offset, i))
        row += max(1, len(team.sponsors))

    category = extend_rows(sheets[5], len(categories) + 1, 2)
    for i, (_, source, team) in enumerate(sorted(categories), 2):
        url = f"{dev}C{source}"
        set_row(category[i], A=Formula(f"{dev}A{source}"),
                B=project_link(f"'Dispatch Calc'!L{team}", f"{dev}B{source}"),
                C=Formula(f"{settings}B{team}"), D=project_link(url, url))
    choices = sorted(filters, key=lambda s: (s != "All projects", not s.startswith("Track: "), s))
    calc = extend_rows(sheets[18], len(choices) + 1, 2)
    for i, choice in enumerate(choices, 2):
        set_row(calc[i], M=choice)
    sheets[10].find(f".//{XML}dataValidation[@sqref='C2']/{XML}formula1").text = (
        f"'Dispatch Calc'!$M$2:$M${len(choices)+1}")


def dispatch_formulas(sheets, first, last, end):
    """One helper row per table visit, following the original Dispatch Calc A:F."""
    log = "'Judge Dispatch'!"
    settings = "'(EDIT) TableJudge Settings'!"
    dispatch = extend_rows(sheets[8], last, first)
    visits = 1 + 5 * (last - first + 1)
    calc = extend_rows(sheets[18], max(visits, end), 2)
    for r in range(first, last + 1):
        # The first name with no tables is the judge waiting for a new set.
        set_row(calc[r], H=Formula(f'IF(AND({log}B{r}<>"",COUNT({log}D{r}:H{r})=0),{r},"")'))
        # Excel does not broadcast the original SUMPRODUCT across a five-column range.
        previous = 1 + (r-first)*5
        repeat = "+".join(f"""COUNTIF('Dispatch Calc'!F$1:F{previous},B{r}&"|"&{c}{r})""" for c in "DEFGH")
        invalid = ",".join(f'AND({c}{r}<>"",COUNTIF(D{r}:H{r},{c}{r})=0)' for c in "IJK")
        set_row(dispatch[r], L=Formula(
            f'IF(B{r}="","",IF(COUNT(D{r}:H{r})=0,"Paste a Next 5 set",'
            f'IF(OR(AND(I{r}<>"",OR(I{r}=J{r},I{r}=K{r})),AND(J{r}<>"",J{r}=K{r})),'
            f'"⚠ Same table picked twice",IF(OR({invalid}),"⚠ Pick not in this row\'s tables",'
            f'IF({repeat}>0,"⚠ Judge already saw one of these",IF(I{r}<>"","Scored","Out judging"))))))'))
        for i, c in enumerate("DEFGH", 2 + (r-first)*5):
            set_row(calc[i], A=r, B=Formula(f'{log}B{r}&""'),
                    C=Formula(f'IF({log}{c}{r}="","",{log}{c}{r})'), D=Formula(f'B{i}<>""'),
                    E=Formula(f'IF(OR(B{i}="",C{i}=""),"",IF(C{i}={log}I{r},3,IF(C{i}={log}J{r},2,'
                              f'IF(C{i}={log}K{r},1,IF({log}I{r}<>"",0,"Allocated")))))'),
                    F=Formula(f'IF(OR(B{i}="",C{i}=""),"",B{i}&"|"&C{i})'))
    set_row(calc[2], I=Formula(f'IF(COUNT(H{first}:H{last})=0,"",INDEX({log}B{first}:B{last},'
                               f'MIN(H{first}:H{last})-{first-1}))'))
    for i in range(3, end + 1):
        set_row(calc[i], I=Formula(f'{settings}B{i}'),
                J=Formula(f'COUNTIFS(C$2:C${visits},I{i},D$2:D${visits},TRUE)'),
                K=Formula(f'IF(I$2="",0,COUNTIF(F$2:F${visits},I$2&"|"&I{i}))'))
    for r in range(3, first - 1):
        # Per-building equivalents of tl, cnt, rotkey, cand and srt. Skip and
        # prior visits are the only exclusions used by the manual spreadsheet.
        load, candidate, key, order, picked = (col(18 + 5*(r-3) + n) for n in range(5))
        loads = f"{load}3:{load}{end}"
        candidates = f"{candidate}3:{candidate}{end}"
        for i in range(3, end+1):
            set_row(calc[i], **{
                load: Formula(f'IF(AND({log}C{r}<>"",{log}D{r}<>"",I{i}<>"",{settings}C{i}<>"",'
                              f'{settings}F{i}<>TRUE,I{i}>={log}C{r},I{i}<={log}D{r}),J{i},"")'),
                candidate: Formula(f'IF(AND(COUNT({load}{i})=1,K{i}=0),J{i},"")'),
                key: Formula(f'IF(COUNT({candidate}{i})=0,"",J{i}*{end}+MOD(COUNT({load}$3:{load}{i})'
                             f'-1+7*MIN({loads}),COUNT({loads})))'),
                order: Formula(f'IF(COUNT({key}{i})=0,"",1+COUNTIF({key}$3:{key}${end},"<"&{key}{i}))')
            })
        set_row(calc[2], **{candidate: Formula(f'COUNTIF({candidates},MIN({candidates}))')})
        for n, spread in enumerate((1, 3, 6, 7, 9), 1):
            set_row(calc[n+1], **{picked: Formula(
                f'IF(COUNT({candidates})<{n},1E+30,INDEX(I3:I{end},'
                f'MATCH(IF({candidate}2>=10,{spread},{n}),{order}3:{order}{end},0)))')})
            blank = '"No tables left"' if n == 1 else '""'
            set_row(dispatch[r], **{col(n+4): Formula(
                f'IF(OR(C{r}="",D{r}=""),"",IF(COUNT(\'Dispatch Calc\'!{candidates})<{n},{blank},'
                f'SMALL(\'Dispatch Calc\'!{picked}2:{picked}6,{n})))')})
        set_row(dispatch[r], J=Formula(f'IF(OR(C{r}="",D{r}=""),"",COUNT(\'Dispatch Calc\'!{loads}))'))
    return visits


def score_formulas(snapshot, sheets, visits, end):
    settings = "'(EDIT) TableJudge Settings'!"
    dev = "'(EDIT) Devpost Project Opt-in E'!"
    calc = "'Dispatch Calc'!"
    scores = extend_rows(sheets[7], end, 4)
    score = "'GENERAL Judge Scores'!"
    helpers = extend_rows(sheets[18], end, 2)
    rankings = extend_rows(sheets[10], end + 1, 5)
    for r in (4, 5):
        cell = rankings[r].find(f"{XML}c[@r='B{r}']")
        cell.set("s", rankings[6].find(f"{XML}c[@r='B6']").get("s"))
    last_col = col(max(10, 9 + len(snapshot.judges)))
    for j in range(3, len(snapshot.judges)+3):
        c = col(j+7)
        count = f'COUNTIF({c}3:{c}{end},"Allocated")'
        set_row(scores[1], **{c: Formula(
            f'{settings}G{j}&IF({count}>0," (📝: "&{count}&")","")')})

    source = 2
    for i, team in enumerate(snapshot.teams, 3):
        matrix = {}
        for j in range(3, len(snapshot.judges)+3):
            matrix[col(j+7)] = Formula(
                f'IF($B{i}="","",IFERROR(INDEX({calc}$E$2:$E${visits},'
                f'MATCH({settings}$G${j}&"|"&$B{i},{calc}$F$2:$F${visits},0)),""))')
        block = f"J{i}:{last_col}{i}"
        set_row(scores[i], A=Formula(f"{settings}A{i}"), B=Formula(f"{settings}B{i}"),
                C=project_link(f"{calc}L{i}", f"{settings}C{i}"),
                I=project_link(f"{dev}C{source}", f"{dev}C{source}"),
                E=Formula(f"SUM({block})"), F=Formula(f"COUNTIF({block},3)"),
                G=Formula(f"COUNT({block})"), H=Formula(f'G{i}+COUNTIF({block},"Allocated")'), **matrix)
        # Rankings use normalized points descending, then first picks ascending.
        final = source + max(1, len(team.sponsors)) - 1
        set_row(helpers[i],
                N=Formula(f'IF(OR(Rankings!C$2="",Rankings!C$2="All projects",Rankings!C$2="Opt-In Prize",'
                          f'Rankings!C$2="Track: "&{dev}Z{source},COUNTIF({dev}A{source}:A{final},Rankings!C$2)>0),'
                          f'{score}D{i},-1)'),
                O=Formula(f'{score}F{i}'),
                P=Formula(f'IF(N{i}<0,"",COUNTIF(N$3:N${end},">"&N{i})+'
                          f'COUNTIFS(N$3:N${end},N{i},O$3:O${end},"<"&O{i})+COUNTIFS(N$3:N{i},N{i},O$3:O{i},O{i}))'),
                Q=Formula(f'IF(OR({i-2}>IF(Rankings!G$2="",25,Rankings!G$2),{i-2}>COUNT(P$3:P${end})),'
                          f'"",MATCH({i-2},P$3:P${end},0))'))
        # Resolve links using the ranked position so filters and new picks
        # change the destination along with the visible project title.
        position = f"{calc}Q{i}"
        target = f'IF({position}="","",INDEX({calc}L$3:L${end},{position}))'
        url = f'IF({position}="","",INDEX({score}I$3:I${end},{position}))'
        set_row(rankings[i+1], **{
            c: Formula(f'IF({position}="","",INDEX({score}{c}$3:{c}${end},{position}))')
            for c in "ABDEFG"
        }, C=project_link(target, f'INDEX({score}C$3:C${end},{position})'),
            H=project_link(url, url), I=project_link(f'IF({calc}N{i}<0,"",{score}I{i})', f'{score}I{i}'))
        source = final + 1


def build_workbook(snapshot: Snapshot) -> bytes:
    # Keep the source drawings, rich text, custom views, styles and validation.
    # Re-serializing the entire workbook through openpyxl drops some of them.
    output = BytesIO()
    batches = [b for b in snapshot.batches if b.state != "abandoned"]
    runs = building_ranges(snapshot)
    extra = max(0, len(runs) - 4)
    last = max(310, len(batches) + 32)
    teams = max(402, len(snapshot.teams) + 2)
    judges = max(302, len(snapshot.judges) + 2)
    with ZipFile(TEMPLATE) as source, ZipFile(output, "w", ZIP_DEFLATED) as target:
        def worksheet(number):
            return ET.fromstring(source.read(f"xl/worksheets/sheet{number}.xml"))

        sheets = {i: worksheet(i) for i in (2, 3, 5, 7, 8, 10, 18)}
        labels, urls = populate_roster(snapshot, sheets[2], sheets[3])
        populate_dispatch(sheets[8], snapshot, labels, runs, batches)
        project_formulas(snapshot, sheets)
        end = max(3, len(snapshot.teams) + 2)
        visits = dispatch_formulas(sheets, 8 + extra, last + extra, end)
        score_formulas(snapshot, sheets, visits, end)

        dispatch_dropdowns(sheets[8], 8 + extra, max(762 + extra, last + extra), teams, judges)
        changed = {f"xl/worksheets/sheet{i}.xml": ET.tostring(sheet, encoding="utf-8")
                   for i, sheet in sheets.items()}
        if urls:
            path = "xl/worksheets/_rels/sheet2.xml.rels"
            relations = ET.fromstring(source.read(path))
            for i, url in enumerate(urls, 1):
                ET.SubElement(relations, PACKAGE + "Relationship", Id=f"project{i}", Type=REL + "/hyperlink",
                              Target=url, TargetMode="External")
            changed[path] = ET.tostring(relations, encoding="utf-8")
        for path in source.namelist():
            target.writestr(path, changed[path] if path in changed else source.read(path))
    return output.getvalue()
