# Publishing changes

The repository is hosted at [rapsar/algeria-civil-records](https://github.com/rapsar/algeria-civil-records). Review and test changes on a branch before pushing.

```bash
python -m unittest discover -s tests -v
git diff --check
git log -1 --stat
```

The initial consolidation branch builds on the existing repository history. It can be published with:

```bash
git push -u origin consolidate-existing-pipeline
```
