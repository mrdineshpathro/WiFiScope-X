# Third-party components

The browser dashboard vendors the minified Chart.js 4.5.1 UMD build in `src/wifiscope_x/web/static/vendor/chart.umd.min.js` so the dashboard works without a CDN, tracking pixel or external browser request. Its MIT license is included next to the file as `CHARTJS-LICENSE.md`.

Optional Python extras are declared in `pyproject.toml`: Rich/Textual for the TUI and openpyxl/reportlab for XLSX/PDF. They are not installed for the dependency-free core.
