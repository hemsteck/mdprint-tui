# Cell lab · discharge tests

A fictional test run for checking table panels and monospaced listings in a four-column print layout. All measurements refer to the same eight cells. Follow the cell ID and bench across panels to compare readings.

<!-- mdprint:span=2 panel_columns=2 repeat=1,2 decimal=3:dot,4:comma,5:dot,6:dot,7:dot,8:comma,9:dot,10:dot rows=keep -->

Table: Discharge measurements
| Cell | Bench | Capacity | Drift | Start | End | Load | Peak | Loss | Uncertainty |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| A01 | East | 2.81 Ah | +0,45% | 4.18 V | 3.02 V | 1.0 A | 31,2 °C | 1.4e−3 W | ±0.02 V |
| A02 | East | 2.73 Ah | −0,1% | 4.19 V | 3.01 V | 1.25 A | 32,65 °C | 9.1e−4 W | ±0.01 V |
| A03 | West | 2.9 Ah | +1,2% | 4.2 V | 3 V | 1.5 A | 33 °C | 2.41e−3 W | ±0.02 V |
| A04 | West | 2.78 Ah | −0,33% | 4.19 V | 3.03 V | 2 A | 35,1 °C | 3e−3 W | ±0.03 V |
| B01 | East | 2.85 Ah | +0,2% | 4.18 V | 3.02 V | 1.0 A | 31,3 °C | 1.1e−3 W | ±0.02 V |
| B02 | East | 2.77 Ah | −0,05% | 4.2 V | 3.01 V | 1.25 A | 32,8 °C | 1.01e−3 W | ±0.01 V |
| B03 | West | 2.88 Ah | +0,1% | 4.2 V | 3 V | 1.5 A | 33,45 °C | 2.1e−3 W | ±0.01 V |
| B04 | West | 2.79 Ah | −0,41% | 4.18 V | 3.02 V | 2 A | 35,3 °C | 3.14e−3 W | ±0.03 V |

## Data archive

<!-- mdprint:min_span=1 max_span=4 size_pt=7 min_pt=6 overflow=shrink -->

```ascii
run-018/
├── east/
│   ├── A01/measurements/discharge/constant-current/calibrated/summary.csv
│   └── B01/measurements/discharge/constant-current/calibrated/summary.csv
├── west/
│   ├── A04/measurements/discharge/constant-current/calibrated/summary.csv
│   └── B04/measurements/discharge/constant-current/calibrated/summary.csv
└── checks/verify-results.json
```

## How to read the run

**Capacity.** A03 delivered 2.9 Ah and A02 delivered 2.73 Ah. Repeat the test at equal loads to compare the cells.

**Temperature.** Both cells at 2 A reached temperatures above 35 °C. Both cells at 1 A stayed below 32 °C. The higher loads used the west bench, so the setup cannot isolate a bench effect.

**Limits.** The end voltages differ by at most 0.03 V. Compare those differences with the uncertainties in the fourth panel before ranking any two cells.

**Repeat test.** Swap benches and repeat each load on both benches. Preserve the cell ID in every file and record the time between charge and discharge.
