name: Hämta förseningar

on:
  schedule:
    - cron: "40 20 * * *"
  workflow_dispatch:
    inputs:
      datum:
        description: "Datum (ÅÅÅÅ-MM-DD), tomt = idag"
        required: false
      dagar:
        description: "Antal dagar bakåt (inklusive datum)"
        required: false
        default: "2"

permissions:
  contents: write

jobs:
  hamta:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4

      - uses: actions/setup-python@v5
        with:
          python-version: "3.12"

      - name: Hämta från Trafikverket
        env:
          TRAFIKVERKET_API_KEY: ${{ secrets.TRAFIKVERKET_API_KEY }}
        run: python hamta.py ${{ github.event.inputs.datum }} --dagar ${{ github.event.inputs.dagar || '2' }}

      - name: Spara data i repot
        run: |
          git config user.name "forseningsbot"
          git config user.email "actions@users.noreply.github.com"
          git add data/forseningar.json
          git diff --cached --quiet || git commit -m "Data $(date -u +%F)"
          git push
