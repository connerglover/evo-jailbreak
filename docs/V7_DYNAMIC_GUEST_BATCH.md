# Dynamic guest-only GD18–GD47 batch

`tools/run_v7_dynamic_guest_batch.py` has no physical port or writer mode. It uses a pinned post-GD17 guest flash/certificate and a disposable `.build` root. It can attempt packaged 256-byte data stages from GD18 onward; GD43–GD47 currently have no packaged data writer and stop as unsupported.

Before each stage, it validates the previous certificate through the existing historical OCR, screenshot hash, event order, probe-age, claim, marker, and parent-chain checks. A newly completed guest certificate is accepted as the next guest parent only after that full check, 13-variable USB export comparison, and exact target-only persistent-flash comparison. This dynamic acceptance is confined to the disposable emulator. Physical continuation still requires an independently reviewed and pinned certificate per stage.

The batch writes a separate durable stage claim before the one-stage guest controller starts. A claim without a complete output, an output without its claim, or any incomplete certificate blocks resume. Completed stages are revalidated and skipped; a writer is never replayed automatically.

The first snapshot exports all 13 archived variables over emulator USB. At each stage, two prewrite gates check the 13-variable USB directory and exact persistent-flash source hash. The postwrite gate exports and byte-compares all 13 variables. The final flash check requires every persistent byte outside the 256-byte target, including signed images and other Archive data, to match the stage source. Emulator boot activity changed file pages `0x90000`, `0x92000`, and the trailing metadata page during the first trial; these lie outside the persistent region and are not claimed as unchanged.

The initial trial-a was stopped during read-only baseline exports before any stage intent. Trial-b stopped at its second prewrite check before the core writer claim because those emulator boot pages changed. Both partial roots are preserved and cannot be resumed automatically.

Fresh trial-c completed GD18, GD19, and GD20 in order. Each stage passed two prewrite 13-name directory checks and a postwrite byte comparison of all 13 USB exports. The boundary SHA-256 values were `3ba6490171046337c758b47147c38c9dd415b0b52fe6586525a17c4e7e207180`, `f15dd1421a19da444f0dd97933e807dcfa784e99560b261db36180b04be6a120`, and `a0abe2f846832e2f3c4913517bd34240a477deca27c068d6bb299447dd46ae87`. The final flash SHA-256 was `b2806432dd1fe1b4d53dc6e565b5573f67b3087b462f3bd145b66c968466e776`.

`python tools/validate_v7_dynamic_guest_batch.py` then passed restart without replay, corrupted screenshot, event-order, and USB-export refusals. It left a deliberate GD21 intent without output in trial-c and verified that resume refuses it. The three completed stage boundaries remain valid when resuming only through GD20.

This proof does not provide a physical batch installer. In particular, its two prewrite gates use exact persistent-flash equality plus a 13-name USB directory, while a future physical batch would need prewrite and postwrite byte comparisons of all 13 exports or separately proved equivalent coverage.
