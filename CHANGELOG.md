# Changelog

What changed for the person who uses Orbit. The format is [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
versions follow [SemVer](https://semver.org/): while it is 0.x, a new stage raises the middle number, a fix the last one.

## Unreleased

### Added
- The plan of the day: `orbit digest`, a file in the vault, an API and a screen (stage 11)
- Who does a task: `--assignee owner|claude`
- Sorting by a field in the tree and on the timeline
- A new look: glass over a solid sheet, an orbit map in analytics (stage 10)
- `orbit db upgrade --force`

### Changed
- A branch other than `main` no longer migrates the live `data/orbit.db` by itself

### Fixed
- A server that runs for days makes a copy of the database every day, not only at start
- Subtasks survive migrations that rebuild a table
- Long names no longer stick out of the orbit map on a narrow screen

## 0.1.0 - 2026-11-25

The first public version: a tree of projects, milestones and tasks, a timeline, analytics, undo, a CLI with `--json`,
import of Claude sessions and commits, export for Tableau, a Windows launcher.
