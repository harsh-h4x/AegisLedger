# Backend demo

1. Install the project with Python 3.10+ and run `aegisledger-server --db lab.sqlite`.
2. Visit http://127.0.0.1:8086/ and optionally fetch Bitcoin recent-block metadata.
3. Submit the prefilled fictional observation, inspect the height discrepancy.
4. Record a training disposition, export case JSON.
5. Stop and restart the same service with `--db lab.sqlite`; refresh cases.
   The reviewed case remains stored and the internal audit verifies.

The actual browser CI uses a controlled provider response, separate from the
captured fictional case workflow; it does not claim a live network snapshot.
