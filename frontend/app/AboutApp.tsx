"use client";

import { useRef, useState } from "react";

const tabs = ["Welcome", "How it works"];

export default function AboutApp() {
  const dialog = useRef<HTMLDialogElement>(null);

  const [activeTab, setActiveTab] = useState(0);
  const tabButtons = useRef<(HTMLButtonElement | null)[]>([]);

  function selectTab(index: number) {
    setActiveTab(index);
    dialog.current?.scrollTo(0, 0);
    tabButtons.current[index]?.focus();
  }

  return (
    <>
      <button
        type="button"
        aria-haspopup="dialog"
        className="about-link"
        onClick={() => {
          dialog.current?.showModal();
          selectTab(0);
        }}
      >
        About this app
      </button>
      <dialog
        ref={dialog}
        aria-label="About the app"
        className="about-app"
        onClick={(event) => {
          const modal = event.currentTarget;
          if (event.target !== modal) return;
          const { left, right, top, bottom } = modal.getBoundingClientRect();
          if (event.clientX < left || event.clientX > right || event.clientY < top || event.clientY > bottom) {
            modal.close();
          }
        }}
      >
        <div className="sticky top-0 flex items-center justify-between border-b border-slate-200 bg-[#faf9f6] pl-5 pr-2 sm:pl-8 sm:pr-5">
          <div role="tablist" aria-label="About the app" className="flex gap-4 sm:gap-6">
            {tabs.map((label, index) => (
              <button
                key={label}
                type="button"
                role="tab"
                id={`about-tab-${index}`}
                ref={(button) => {
                  tabButtons.current[index] = button;
                }}
                aria-controls={`about-panel-${index}`}
                aria-selected={activeTab === index}
                tabIndex={activeTab === index ? 0 : -1}
                onClick={() => selectTab(index)}
                onKeyDown={(event) => {
                  switch (event.key) {
                    case "ArrowLeft":
                    case "ArrowRight":
                      selectTab(1 - index);
                      break;
                    case "Home":
                      selectTab(0);
                      break;
                    case "End":
                      selectTab(tabs.length - 1);
                      break;
                    default:
                      return;
                  }
                  event.preventDefault();
                }}
              >
                {label}
              </button>
            ))}
          </div>
          <button
            type="button"
            aria-label="Close"
            className="grid size-11 place-items-center border-0! bg-transparent! p-0! hover:bg-slate-200!"
            onClick={() => dialog.current?.close()}
          >
            <svg
              aria-hidden="true"
              width="20"
              height="20"
              viewBox="0 0 20 20"
              stroke="currentColor"
              strokeWidth="1.8"
              strokeLinecap="round"
            >
              <path d="M5 5l10 10M15 5L5 15" />
            </svg>
          </button>
        </div>
        <article
          role="tabpanel"
          id="about-panel-0"
          aria-labelledby="about-tab-0"
          hidden={activeTab !== 0}
          tabIndex={0}
          className="space-y-4 px-5 py-6 sm:px-8 sm:py-8"
        >
          <h2 className="text-2xl! leading-tight sm:text-3xl!">About the HackPrinceton Judging App</h2>
          <p>
            Hi! My name is Andrew, and I’m one of the organizers of HackPrinceton. My philosophy behind the app is to
            make it both minimal and robust.
          </p>
          <p>
            Previously, organizers had to figure out which teams each judge should visit and manually enter their scores
            into a Google Sheet. With hundreds of projects, this ends up being a lot of repetitive work. I built this
            app so judges can enter their own rankings and automatically get their next batch of five teams.
          </p>
          <p>
            One of my main goals was to make judging fairer while keeping the algorithm relatively simple. The app
            prioritizes teams that have been judged fewer times. It also tries to avoid grouping the same teams together
            repeatedly and, when possible, assigns judges tables that are close to each other.
          </p>
          <p>
            One thing I think is especially cool is how a small change can make judging a lot more efficient. For
            example, let’s say I’m judging a batch of five teams and I just finished talking to the first team. As soon
            as I click <strong>Evaluated</strong>, the app can assign that team to another judge if they still need more
            reviews. They don’t have to wait for me to finish judging the other four projects.
          </p>
          <p>
            I also wanted the app to be reliable, especially since so many people depend on it during the hackathon. For
            example, receiving emails can be a little finicky depending on the company a judge works for, so judges can
            sign in with a personal code they get at check-in. Organizers can also export the current state of judging
            at any point and pick up where they left off in Google Sheets if the app goes down.
          </p>
          <p>
            As an organizer, I wanted to be able to pull up one screen and immediately see how many teams still need to
            be judged and whether we should move judges from one building to another.
          </p>
          <a className="block" href="/images/organizer-preview.png" target="_blank" rel="noreferrer">
            Check out the organizer view <span aria-hidden="true">↗</span>
            <img
              className="mt-2 rounded-lg border border-slate-200"
              src="/images/organizer-preview.png"
              width="1260"
              height="750"
              loading="lazy"
              alt="Sample dashboard showing review progress across two buildings"
            />
          </a>
          <p>
            If you have any ideas for how to improve the app, I’d love to hear them! Feel free to edit and adopt the
            project on{" "}
            <a href="https://github.com/andrewkni/hackpton-judging" target="_blank" rel="noreferrer">
              GitHub
            </a>
            .
          </p>
          <p>Thanks so much for testing my app, good luck and have fun!</p>
          <footer className="border-t border-slate-200 pt-4">
            <strong>Andrew Ni</strong>
            <p>
              Princeton COS ’29 ·{" "}
              <a href="https://www.linkedin.com/in/andrew-ni-9aa199321/" target="_blank" rel="noreferrer">
                LinkedIn
              </a>
            </p>
            <small className="mt-4 block text-xs!">
              Thanks to{" "}
              <a href="https://github.com/Kevin-Liu-01/Podium" target="_blank" rel="noreferrer">
                Podium
              </a>{" "}
              for the priority framework and the HackPrinceton team for designing the judging process.
            </small>
          </footer>
        </article>
        <article
          role="tabpanel"
          id="about-panel-1"
          aria-labelledby="about-tab-1"
          hidden={activeTab !== 1}
          tabIndex={0}
          className="space-y-3 px-5 py-6 sm:px-8 sm:py-8"
        >
          <h2 className="text-2xl! leading-tight sm:text-3xl!">How judging works</h2>
          <p>
            You visit five teams at a time, then rank your favorites. Each time you submit a batch, the app checks which
            teams still need a visit.
          </p>

          <h3>How do I get my next five projects?</h3>
          <p>
            The app looks for available teams in your building that you haven’t visited or marked absent. It gives
            priority to teams with fewer reviews, including reviews in progress. Then it tries to vary which teams
            compete against each other and keep your tables close together.
          </p>
          <p>
            Tap <strong>Evaluated</strong> after each demo. That frees the team to meet another judge while you finish
            your batch. If fewer than five teams are available, you may need to wait.
          </p>

          <h3>What if a team is missing?</h3>
          <p>
            If the team is presenting to another judge, come back later. If nobody’s there, choose{" "}
            <strong>Absent</strong>. A team’s first submitted absence doesn’t affect its average or use up a review.
            Another judge can try again. Each later absence counts as a zero-point review, so a team that never returns
            won’t keep drawing judges away from other demos.
          </p>

          <h3>Why score 3–2–1?</h3>
          <p>
            One judge’s 7 out of 10 might be another’s 9. Ranking projects within a batch lets judges compare demos they
            just saw without having to agree on what a 7 means.
          </p>
          <p>
            Rank your top three demos, or all of them if you saw fewer than three. First place earns{" "}
            <strong>3 points</strong>, second earns <strong>2</strong> and third earns <strong>1</strong>. Other
            evaluated projects earn zero. Reviews count when you submit.
          </p>

          <h3>How do organizers use the results?</h3>
          <p>
            The live dashboard shows which buildings still need judges. Organizers can correct a submitted ballot in the
            batch log and record why. For finalist selection, teams appear in each track by average points per counted
            review. A first and a third, for example, give a team 4 points across 2 reviews, for an average of 2.
          </p>
          <p className="border-t border-slate-200 pt-4">
            <a href="https://github.com/andrewkni/hackpton-judging#development" target="_blank" rel="noreferrer">
              See the technical details on GitHub <span aria-hidden="true">↗</span>
            </a>
          </p>
        </article>
      </dialog>
    </>
  );
}
