---
name: release-notes
description: Summarise the commits since the last git tag as release notes. Use when asked for release notes, a changelog, or what changed since the last release.
---

# Release notes since the last tag

## 1. Find the range

```bash
git describe --tags --abbrev=0 2>/dev/null
```

- If that prints a tag, the range is `<tag>..HEAD`.
- If there are no tags, the range is the whole history (`HEAD`). Say so in the notes
  ("No previous tag; covers all commits up to <short sha>").
- If the user names a tag or range, use that.

## 2. Collect the changes

```bash
git log <range> --no-merges --format='%h %ad %an%n%s%n%b%n---' --date=short
git diff --stat <range-start> HEAD       # use the empty tree with no tag: git diff --stat $(git hash-object -t tree /dev/null) HEAD
```

Commit messages here are often vague ("Pushed new changes"), so do not rely on them alone.
For each commit, look at `git show --stat <sha>` and read the diff where the message does not
say what changed. Describe what the change does for someone running TwentyOne.

## 3. Write the notes

Use this structure; leave out empty sections:

```markdown
## <next version or "Unreleased"> (<today's date>)

<one or two sentence summary>

### Added
### Changed
### Fixed
### Setup / upgrade notes
- New or renamed variables in .env.example, new Docker volumes, rebuilds needed,
  model files to download.

<N> commits, <first sha>..<last sha>
```

Group by user-visible effect, not one bullet per commit. Mention endpoints
(`/ask`, `/ingest`, ...) and backends (NVIDIA / AMD / CPU) by name when they are affected.
Do not invent changes that are not in the diff.

## 4. Output

Print the notes in the reply. Only write them to a file (e.g. `CHANGELOG.md`) or create a tag
if the user asks.
