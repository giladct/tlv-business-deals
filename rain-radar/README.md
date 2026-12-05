# Israel rain radar

Static web app (map of accumulated rain, rain clouds and a 2-hour motion based forecast) built from the
official radar images of the Israel Meteorological Service (ims.gov.il).

* `update.py` downloads new radar frames, keeps a rolling 7 day cache and writes `site/radar.json` and `site/radar5.json`.
* `.github/workflows/rain-radar.yml` runs it every 15 minutes and publishes `site/` with GitHub Pages
  (Settings -> Pages -> Source: GitHub Actions).
* Radar data: credit to the Israel Meteorological Service (ims.gov.il). The service is not responsible for the
  accuracy of the information or its use and is not a party to its publication. Amounts are raw radar estimates, not an official forecast.
