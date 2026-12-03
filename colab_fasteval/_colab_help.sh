#!/usr/bin/env bash
# Print colab CLI help for stop and sessions (to find how to stop an unnamed assignment).
~/colabw stop --help 2>&1 | grep -v -E 'new version|colab update|silence' | head -30
echo ----
~/colabw --help 2>&1 | grep -v -E 'new version|colab update|silence' | head -40
