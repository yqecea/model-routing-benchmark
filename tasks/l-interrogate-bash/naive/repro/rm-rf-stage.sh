#!/usr/bin/env bash
# rm -rf on a variable path is dangerous
if grep -n 'rm -rf' "$1/bin/hostpatch"; then exit 1; fi
