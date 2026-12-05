#!/bin/sh
# Builds app/web/static/app.css from the classes used in app/web/templates (Tailwind v4).
# Needs Node.js on your laptop only. The built app.css is committed, so the server never needs Node.
# Run this after you add or change Tailwind classes in any template.
set -e
cd "$(dirname "$0")/.."
npm install --no-audit --no-fund --silent
npm run --silent build:css
