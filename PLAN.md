# Project phases

1. **Application setup** — Connect the Next.js frontend to a FastAPI backend that validates requests and returns responses.
2. **Database integration** — Store events, venues, teams, and judges in PostgreSQL. Manage schema changes with Alembic.
3. **Authentication and permissions** — Provision the organizer in the terminal and use personal codes for judges. Scope each session to the events it can access.
4. **Project assignments** — Generate five-team batches in Python, prioritize teams with fewer reviews, and prevent overlapping reservations.
5. **Judging workflow** — Let judges record visits and submit rankings on mobile. Give organizers access to the same workflow. Verify concurrent judging against real PostgreSQL before proceeding.
6. **Assignment optimization** — Implement the search algorithm in C++ and compare its correctness and performance with the Python version.
7. **Event management and results** — Add event setup, CSV imports, live monitoring, ranking corrections, leaderboards, and separate sponsor submission lists.
8. **Testing and deployment** — Simulate a full event, test the workflow across devices, and rehearse judging before launch.

[Judging rules and test cases](docs/architecture.md)
