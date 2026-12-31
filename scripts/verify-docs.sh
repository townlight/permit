#!/usr/bin/env bash
set -euo pipefail

# Historical evidence keeps its original identity. These are not current release claims.
required=(
  "README.md"
  "README.txt"
  "CHANGELOG.md"
  "CONTRIBUTING.md"
  "LICENSE"
  "LICENSE-CODE"
  "LICENSE-DOCS"
  ".gitignore"
  "AGENTS.md"
  "USER-MANUAL.md"
  "SECURITY.md"
  "SUPPORT.md"
  "CODE_OF_CONDUCT.md"
  ".github/PULL_REQUEST_TEMPLATE.md"
  ".github/ISSUE_TEMPLATE/bug_report.md"
  ".github/ISSUE_TEMPLATE/feature_request.md"
  ".github/ISSUE_TEMPLATE/config.yml"
  "docs/RECONCILIATION.md"
  "docs/MILESTONES.md"
  "docs/IMPLEMENTATION_PLAN.md"
  "docs/github-discussions-seed.md"
  "MILESTONE_0_7_DONE.md"
  "PRODUCTION_DEPTH_INTAKE_PERSISTENCE_DONE.md"
  "docs/index.html"
  "docs/browser-qa-civicpermit-v1.0.0-summary.md"
  "pyproject.toml"
  "townlight_permitting/__init__.py"
  "townlight_permitting/main.py"
  "townlight_permitting/persistence.py"
  "townlight_permitting/requirement_lookup.py"
  "townlight_permitting/integration_mocks.py"
  "townlight_permitting/intake_review.py"
  "townlight_permitting/submittal_outline.py"
  "townlight_permitting/records_export.py"
  "townlight_permitting/public_ui.py"
  "install-manifest.json"
  "docs/AGENT-API.md"
  "docs/llms.txt"
  "townlight_permitting/agent_ready.py"
  "tests/test_agent_ready.py"
)

echo "==> Required-artifact check"
for file in "${required[@]}"; do
  if [[ ! -f "$file" ]]; then
    echo "FAIL: missing required artifact: $file" >&2
    exit 1
  fi
done

echo "==> Current-facing shipped/planned truth check"
current_files=("README.md" "README.txt" "USER-MANUAL.md" "docs/index.html")
bad_markers=(
  "permit approvals are available"
  "legal advice is available"
  "live GIS is available"
  "live LLM calls are available"
  "permit application ingestion is available"
  "permitting-system integrations are available"
  "production staff-review queues are available"
  "v0.2.0 permit pre-application product release"
  "permit pre-application product release"
  "current product release"
)

for file in "${current_files[@]}"; do
  for marker in "${bad_markers[@]}"; do
    if grep -Fqi "$marker" "$file"; then
      echo "FAIL: stale/planned-as-shipped marker '$marker' found in $file" >&2
      exit 1
    fi
  done
done

echo "==> Manual structure check"
for file in README.md README.txt USER-MANUAL.md USER-MANUAL.txt; do
  if ! grep -Fq "Windows 1.13.0.3 current release" "$file"; then
    echo "VERIFY-DOCS: missing current release header in $file"
    exit 1
  fi
  if ! grep -Fq "Agent-Ready Standard v1.0" "$file"; then
    echo "VERIFY-DOCS: missing Agent-Ready Standard v1.0 section in $file"
    exit 1
  fi
done

for file in README.md USER-MANUAL.md; do
  if ! grep -Fq "Townlight Permitting implements the" "$file" || ! grep -Fq "ForkCommons Agent-Ready Standard v1.0" "$file"; then
    echo "VERIFY-DOCS: missing Agent-Ready Standard v1.0 body sentence in $file"
    exit 1
  fi
done

for file in README.txt USER-MANUAL.txt; do
  if ! grep -Fq "  - Agent-Ready Standard v1.0" "$file"; then
    echo "VERIFY-DOCS: missing Agent-Ready Standard v1.0 TOC entry in $file"
    exit 1
  fi
done

for file in README.md USER-MANUAL.md; do
  if ! grep -Fq 'id="toc-agent-ready-standard-v10"' "$file"; then
    echo "VERIFY-DOCS: missing clickable Agent-Ready Standard v1.0 TOC entry in $file"
    exit 1
  fi
done

for file in README.md USER-MANUAL.md; do
  if ! grep -Fq "## Agent-Ready Standard v1.0" "$file"; then
    echo "VERIFY-DOCS: missing Agent-Ready Standard v1.0 heading in $file"
    exit 1
  fi
done

for file in README.md README.txt USER-MANUAL.md USER-MANUAL.txt; do
  release_line=$(grep -n "Windows 1.13.0.3 current release" "$file" | head -n 1 | cut -d: -f1 || true)
  contents_line=$(grep -n -E "^(## )?Contents$" "$file" | head -n 1 | cut -d: -f1 || true)
  if [[ -z "$release_line" || -z "$contents_line" || "$release_line" -ge "$contents_line" ]]; then
    echo "VERIFY-DOCS: release header must appear above the contents list in $file"
    exit 1
  fi
  arch_line=$(grep -n -E "^(## )?Architecture$" "$file" | head -n 1 | cut -d: -f1 || true)
  agent_line=$(grep -n -E "^(## )?Agent-Ready Standard v1.0$" "$file" | head -n 1 | cut -d: -f1 || true)
  next_line=$(grep -n -E "^(## )?Describe a project and read source grounded guidance$" "$file" | head -n 1 | cut -d: -f1 || true)
  if [[ -z "$arch_line" || -z "$agent_line" || -z "$next_line" || "$agent_line" -le "$arch_line" || "$agent_line" -ge "$next_line" ]]; then
    echo "VERIFY-DOCS: Agent-Ready section must sit between Architecture and Describe a project in $file"
    exit 1
  fi
done

echo "VERIFY-DOCS: PASSED"
