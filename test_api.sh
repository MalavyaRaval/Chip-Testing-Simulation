#!/bin/bash
API_KEY="MY-API-KEY"
BASE="http://localhost:8000"

echo "=== Health Check ==="
curl -s $BASE/health | python3 -m json.tool

echo ""
echo "=== Submit High Priority Simulation ==="
curl -s -X POST $BASE/jobs \
  -H "x-api-key: $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"job_type": "simulation", "priority": 15, "design_id": "chip-A100"}' \
  | python3 -m json.tool

echo ""
echo "=== Submit Lint Job ==="
JOB=$(curl -s -X POST $BASE/jobs \
  -H "x-api-key: $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"job_type": "lint", "priority": 5, "design_id": "chip-H100"}')
echo $JOB | python3 -m json.tool
JOB_ID=$(echo $JOB | python3 -c "import sys,json; print(json.load(sys.stdin)['job_id'])")

echo ""
echo "=== Check Job Status ==="
sleep 2
curl -s $BASE/jobs/$JOB_ID \
  -H "x-api-key: $API_KEY" | python3 -m json.tool

echo ""
echo "=== List All Jobs ==="
curl -s "$BASE/jobs?limit=5" \
  -H "x-api-key: $API_KEY" | python3 -m json.tool

echo ""
echo "=== Filter by Design ==="
curl -s "$BASE/jobs?design_id=chip-A100" \
  -H "x-api-key: $API_KEY" | python3 -m json.tool

echo ""
echo "=== Stats ==="
curl -s $BASE/jobs/stats \
  -H "x-api-key: $API_KEY" | python3 -m json.tool

echo ""
echo "=== Live Worker Status ==="
curl -s $BASE/workers/live \
  -H "x-api-key: $API_KEY" | python3 -m json.tool

echo ""
echo "=== No API Key (should get 403) ==="
curl -s $BASE/jobs | python3 -m json.tool