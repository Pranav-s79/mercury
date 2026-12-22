# One command that hands out the work

Status: built, tested with fake workers, and run once with real ones ([trial.md](trial.md)), one failed gate and repair included.

`make next` shows where every block stands and what comes next. `make go BLK=x` works until a stop point.
`make approve`, `make reject WHY="..."` and `make retry` are the person's side; agents are refused.

**Order:** spec, your signature, architecture, your approval, RTL, tests, checks, your approval, synthesis, PD, your approval, docs.

**Each block's owner decides how far it goes** in `designs/<blk>/flow.toml`: where to stop, where to ask, what to skip, whether tests are
written before or after the RTL, how many tries, and how many tokens. A typo there is an error, so a stop point can't vanish by accident.

**Choices**
- Checks run as scripts. A model is called only when one fails, and the failure decides who gets it: weak tests go to verif, lint goes to rtl, a failing test is triaged first.
- Every result is tied to the files it was based on. Change the spec and everything after it is due again. Work a person wrote is never overwritten without asking.
- State is one small committed file per block, so teammates see the same picture after a pull.
- RTL first, tests right behind, is the default because the tests' author must differ from the RTL's. Research found no evidence that parallel or offset is better.

**Tested:** 41 edge cases in `tests/test_orchestrate.py`, plus `tests/test_cli.py`, which uses the real agent program with a stand-in for the model.

**Limits:** one run at a time per folder. RTL and tests take turns; running them at once needs two clones. The budget is checked between
runs, so one run can go over it. `flow.toml` ownership is a courtesy check by git name, not security.
