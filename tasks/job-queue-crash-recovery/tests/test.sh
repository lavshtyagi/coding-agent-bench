#!/bin/bash
# Runs in a clean container that holds only the agent's huey package.
mkdir -p /logs/verifier
echo 0 > /logs/verifier/reward.txt
if python /tests/grade.py /app/huey/huey /logs/verifier; then
  echo 1 > /logs/verifier/reward.txt
fi
