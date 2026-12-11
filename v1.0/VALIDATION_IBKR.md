[English](VALIDATION_IBKR.md) | [简体中文](VALIDATION_IBKR_ZH.md)

# v0.1 Delivery check record

> English translation of the author's original Chinese notes ([VALIDATION_IBKR_ZH.md](VALIDATION_IBKR_ZH.md)).

Date: 2026-11-15.

## Verified

- `python -m unittest discover -s tests -v`: **26 pass**.
- Math references: classic BSM price/Delta/Gamma, put-call parity, IV inversion, Charm time direction, hand-calculated GEX values, RR25 contract selection.
- Data boundaries: the first cumulative value is not a trade, consecutive same-price updates, Last isolated across subscriptions, standby on delayed data and disconnect, volume reset, baseline rebuilt after queue drops, no new signals after the close.
- Subscriptions: a one-way 100-point move in spot stays within the configured lines; line errors shrink the budget and retrying stops after three.
- Trading calendar: market closed on 2026-11-26, early close at 13:00 ET on 2026-11-27.
- Rules: Charm's 20 points alone don't trigger a direction; standby before 15:30; missing OI returns unavailable rather than 0.
- HTTP: demo main page, snapshot, read-only debug, health check; non-GET write requests are rejected.
- IBKR request stub: produces only contract discovery and market-data subscribe/unsubscribe calls, never trading endpoints.
- 9 Python source files pass syntax parsing; embedded JavaScript passes `node --check`.

One Charm test failed in the first round: the contract chosen by the test was too far out of the money for a 15-minute expiry, so numeric Delta rounded to 0.
After changing the test input to a near-the-money but still OTM contract it passed; production rules were not loosened and the Charm calculation was not changed to suit the test.

## Unverified / environment limits

- Not signed in to a user IBKR account, no real Gateway/TWS connected, and SPX/SPXW market-data entitlement and actual OI returns unconfirmed.
- Unverified: real gateway reconnects, protocol compatibility of the latest Gateway and SDK, continuous running, closing-bell peak load.
- Responsive styles for desktop and mobile are written. Real Chromium screenshot checks were limited by the runtime environment: the system browser was forbidden from creating its local process-singleton socket, and downloading the bundled browser also failed.
  So no claim is made that pixel-level layout acceptance in a real browser is done.
- Browserless DOM dynamic checks pass: no script errors, 2 demo Feed rows, 39 GEX rows, demo label, backend degradation greyed out, standby on failed page requests.
- The checks don't mean the trading rules have predictive advantage, nor that the third-party algorithm in the screenshots was replicated.

## Reproduce

```bash
python -m pip install -r requirements-dev.txt
python -m unittest discover -s tests -v
```

The front-end DOM check used a separate temporary jsdom environment only for this delivery check; it is not a dependency for running the program, and the dashboard doesn't need Node.js.
