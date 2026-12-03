# global-iptv-monitor
Automatic IPTV monitoring system

name: Global IPTV Monitor

on:
  schedule:
    - cron: '17 */6 * * *'
  workflow_dispatch:

permissions:
  contents: write

jobs:
  monitor:
    runs-on: ubuntu-latest

    steps:
      - name: Download project
        uses: actions/checkout@v4

      - name: Setup Python
        uses: actions/setup-python@v5
        with:
          python-version: '3.12'

      - name: Run IPTV Monitor
        run: python monitor.py

      - name: Save results
        run: |
          git config user.name "IPTV Monitor"
          git config user.email "actions@github.com"

          git add -A

          if ! git diff --cached --quiet; then
            git commit -m "Automatic IPTV monitoring update"
            git push
          else
            echo "No new results to save."
          fi
