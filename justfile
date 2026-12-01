shipyard := "uvx --from 'git+https://github.com/chris-peterson/shipyard@v2' shipyard"
playwright := "uv run -q --with playwright==1.65.2"

# What this is, and every recipe there is
[private]
default:
    @echo ""
    @echo "  masthead stands up a docsify site for a repo and keeps it current."
    @echo ""
    @echo "  New here?              just try"
    @echo "  Changed the template?  just record-template, then just test test-browser"
    @echo ""
    @just --list --unsorted --list-prefix '    ' --list-heading ''

# Open an interactive session with the local plugin loaded
[group('try it out')]
try:
    claude --plugin-dir .

# Run the script tests (init scaffold, update, announcements)
[group('check your work')]
test:
    python3 -m unittest discover -s tests

# Scaffold a site and drive it in Chromium (needs uv and the network)
[group('check your work')]
test-browser:
    {{playwright}} playwright install chromium
    {{playwright}} python3 -m unittest discover -s tests/browser -v

# Record the docsify template in its history, after changing it
[group('check your work')]
record-template:
    python3 skills/init-docs/scripts/docsify/template_blocks.py record

# Check the plugin the way the projection job does (needs `claude` on PATH)
[group('check your work')]
check:
    {{shipyard}} validate

# Regenerate the artifacts and list what the projection job would commit
[group('check your work')]
check-generated:
    {{shipyard}} generate
    git --no-pager diff --stat

# Render the docs site into docs/: skill pages, the spec, and index.html
[group('docs')]
docs:
    {{shipyard}} build-docs

# Render the docs site, then serve it locally and open it
[group('docs')]
docs-preview: docs
    npx docsify-cli serve docs --open
