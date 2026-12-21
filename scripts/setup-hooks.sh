#!/bin/sh
# Point Git at the versioned hooks in .githooks/ for this repository.
set -e
cd "$(git rev-parse --show-toplevel)"
git config core.hooksPath .githooks
chmod +x .githooks/*
echo "Git hooks enabled: core.hooksPath=$(git config core.hooksPath)"
