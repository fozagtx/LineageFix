# Submission checklist

Tracking for hackathon submission. Kept out of `README.md` so the README stays a project document rather than an event artifact.

## Done

- [x] Apache License 2.0 included in `LICENSE`
- [x] Project overview, setup, configuration, and troubleshooting in `README.md`
- [x] Architecture diagram in `README.md`
- [x] Component boundaries and safety rules in `docs/architecture.md`
- [x] Public repository at https://github.com/fozagtx/LineageFix
- [x] Backend and frontend test suites pass (31 backend, 6 frontend, `tsc -b` clean)

## Remaining

- [ ] Confirm submission fields and deadlines against the official hackathon rules
- [ ] Record a 60-90 second demo showing evidence collection and a `conflicted` decision, then add the URL
- [ ] Add 4-6 annotated screenshots of the review workspace
- [ ] Verify the end-to-end workflow against a real DataHub deployment and GitHub repository

## Notes

The demo can be recorded without DataHub. `POST /collect` runs fully against `examples/arbitration_fixture` and produces three contract facts and three usage facts. Feeding those to `POST /analyze` with a removed column returns `conflicted`, which demonstrates the core claim. `POST /analyze` reports `not_ready` without DataHub credentials, which is correct behavior rather than a failure.
