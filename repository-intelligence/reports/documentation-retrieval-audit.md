# Whole-corpus documentation extraction audit

Step 5.5.5.7.8 covers the eight eligible Apache Airflow documentation
snapshots in the live Repository Intelligence database on December 11,
2026. Each run was pinned to an explicit release and acquisition ID.
The original inventory of 1,813 HTML revisions and 14 OpenAPI revisions
still held. The latest eligible 3.4.1 snapshot was acquisition 34.

## Execution and baseline

PostgreSQL 16.16 accepted connections. The database occupied
447,437,847 bytes. The PostgreSQL volume had about 950 GiB free and the
Windows host drive had 842,169,556,992 bytes free. The retrieval schema
installation ledger had one row. The other 19 retrieval tables had
zero rows, including extraction profiles, attempts, generations,
coverage exceptions, and publications. Local DAG parsing reported no
import errors, and the live Airflow scheduler registered
`repository_intelligence_retrieval_generation`.

The first scheduler attempts failed before snapshot pinning.
`PostgresHook` selected psycopg 3 in the live image, while retrieval
storage calls psycopg2 session controls and uses its JSON adapter.
The DAG now uses a psycopg2 connection factory through the existing hook
and connection ID. This adapter change is outside both extraction
implementation manifests. The profiles measured before execution matched
the stored profiles after the retry. The failed Airflow runs were
retained. They wrote no retrieval attempt or generation rows.
After the adapter change, all three targeted orchestration tests passed
in the existing Airflow image.

Implementation provenance used Git commit
`834eebdc635f1bfb2521546b444702215a705ba6` and
`implementation_dirty=true`. The worker uses the mounted repository
files and the explicit provenance parameters.

| Kind | Algorithm | Parser | Fingerprint | Implementation digest |
| --- | --- | --- | --- | --- |
| HTML | release-notes-html-v4 | html.parser, Beautiful Soup 4.15.0, Python 3.14.10 | `f3de590bec71fafabd7baa0f0c781fd7b2785aedee196999eb2c276ed761676d` | `fa06539b5c9e74713daafecc205656d7d1daf47eebd31a42b6457bb8dffb99f8` |
| OpenAPI | openapi-v1 | PyYAML 6.0.3 | `e78f153457e5aa0612b5078a822ff96fe73b0f54847fe23d8e164c1f15abfed0` | `f5a32208c91e2b5af40e36529614adea60a43c2ec68f6c4084009844429c11f2` |

Run the following verification commands in the local Airflow project.
Use unique run IDs for any intentionally repeated audit. The original
successful series used the suffix `-build` and the original failing
series used `-initial` or `-repeat`.

```sh
docker exec airflow_daa7a6-dag-processor-1 airflow dags list-import-errors --local --output json
docker exec airflow_daa7a6-space-weather-db-1 pg_isready -U repository_intelligence -d repository_intelligence
docker exec airflow_daa7a6-space-weather-db-1 df -h /var/lib/postgresql/data
docker exec airflow_daa7a6-scheduler-1 airflow dags unpause repository_intelligence_retrieval_generation
docker exec airflow_daa7a6-scheduler-1 airflow dags trigger repository_intelligence_retrieval_generation \
  --run-id retrieval-audit-2026-12-11-2.10.5-23-build \
  --conf '{"release":"2.10.5","acquisition_id":23,"git_commit":"834eebdc635f1bfb2521546b444702215a705ba6","implementation_dirty":true}'
docker exec airflow_daa7a6-scheduler-1 airflow dags state repository_intelligence_retrieval_generation retrieval-audit-2026-12-11-2.10.5-23-build
```

The scheduler driver waited for terminal state before triggering the next
release and restored the DAG's original paused state after the series.
The build task logged one progress event per completed member. Airflow
task duration includes snapshot pinning, worker startup, database
round trips, and assembly. The extraction and persistence columns
measure only extractor calls and atomic bundle writes, respectively.

## Membership, performance, and repeat build

| Release | Acquisition | Generation | HTML actual/expected | OpenAPI actual/expected | Extraction s | Bundle writes s | Task s | Queue to finish s |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 2.10.5 | 23 | 1 | 246/246 | 1/1 | 5.49 | 34.39 | 46.36 | 47.54 |
| 2.11.0 | 22 | 2 | 246/246 | 1/1 | 5.64 | 34.25 | 46.34 | 47.40 |
| 3.0.6 | 21 | 3 | 197/197 | 2/2 | 3.78 | 20.17 | 29.08 | 29.51 |
| 3.1.7 | 20 | 4 | 204/204 | 2/2 | 4.03 | 21.31 | 30.72 | 31.74 |
| 3.2.1 | 19 | 5 | 209/209 | 2/2 | 4.60 | 23.06 | 32.95 | 33.45 |
| 3.3.1 | 18 | 6 | 231/231 | 2/2 | 5.64 | 27.63 | 39.25 | 40.35 |
| 3.4.0 | 33 | 7 | 240/240 | 2/2 | 6.47 | 31.76 | 44.46 | 45.92 |
| 3.4.1 | 34 | 8 | 240/240 | 2/2 | 6.50 | 31.74 | 44.31 | 46.15 |

The successful series extracted 1,827 revisions, reused zero prior bundles,
and recorded 1,827 completed storage attempts, zero extraction or persistence
failures, and zero missing membership. No revision was skipped. Nine earlier
Airflow invocations failed at session setup, before an extraction attempt
existed. Each stored build digest matched recomputation from its canonical
manifest, and each manifest member array matched the stored membership and
output digests.

The controlled repeat used 3.4.1 acquisition 34 with run ID
`retrieval-audit-2026-12-11-3.4.1-34-reuse-check`. It returned generation 8,
the same 242 members, and digest
`6f3f734b48e683b9e99be399cf84bc628e0f9c0d93523725dd0ad299e62f6139`.
It reused the assembled generation as a whole in 0.48 seconds of task time
and 1.40 seconds from queue to finish. The task reports zero revision-loop
hits for this fast path because it returns before iterating over revisions.
The before and after counts were identical at eight generations,
1,827 bundles, and 1,827 attempts.

All eight remain assembled in `building`. Every current publication
selection returns its pinned acquisition and a null generation, indicating
pending retrieval. The publication and coverage-exception tables remain
empty. The manual DAG is paused again.

| Generation | Acquisition | Viewer page associations | Viewer checks confirmed | Manifest digest |
| --- | --- | --- | --- | --- |
| 1 | 23 | 1 | 1 | `5ce2f05b0ab3e52c0cafe76e964337dca9741230af65e0faddd3dda40c8a00f6` |
| 2 | 22 | 1 | 1 | `da8777260d7391d4dc70999e61a69e0df69662b0204cc9790f0633c087121420` |
| 3 | 21 | 2 | 2 | `0cde8a83ff5952bcb247bfc9a36f0216659d0b8d864241d3d35c77fe9215c260` |
| 4 | 20 | 2 | 2 | `7c67db0a003f90e3c1a343ba4ae39d2fe55314296c510ab862958ca0311c3eff` |
| 5 | 19 | 2 | 2 | `52a4856df95e7550c63911f112ba4fe970a601ec4d773438bb0a1f821a82cd7a` |
| 6 | 18 | 2 | 2 | `73fb862653b495cbca7b118353538a5869d2b1ca2fa8a95ca29fdf0843c1fe53` |
| 7 | 33 | 2 | 2 | `3279c40b05f3cf23829f21b136a81983210fbdd9e17652f33a03d1e8bc9bc878` |
| 8 | 34 | 2 | 2 | `6f3f734b48e683b9e99be399cf84bc628e0f9c0d93523725dd0ad299e62f6139` |

## Units, chunks, exact evidence, and anchors

The stored output contains **65,958 logical units**
and **62,082 chunks**. Release notes contribute
40,573 chunks (65.4%). Repeated historical
observations across source releases are not separate software changes.
Counts below are stored identifier occurrences and literal rows, not
distinct values or inferred errors. Anchor columns distinguish a unit's own
HTML anchor, an ancestor anchor, and an absent HTML anchor. OpenAPI
operations cite the spec and internal pointer.

| Release | Type | Units | Searchable | Context-only | Own anchor | Ancestor anchor | No anchor | Aliases | Chunks | Local p50/p95 | Local max | Indexed p50/p95 | Indexed max | Local >6k | Indexed >6k | Identifiers | Literals |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 2.10.5 | configuration | 379 | 360 | 19 | 379 | 0 | 0 | 379 | 360 | 214 / 555 | 1137 | 296 / 646 | 1219 | 0 | 0 | 1237 | 879 |
| 2.10.5 | narrative | 1453 | 1243 | 210 | 1448 | 5 | 0 | 163 | 1261 | 482 / 2947 | 5862 | 549 / 2983 | 5909 | 0 | 0 | 5364 | 6262 |
| 2.10.5 | openapi_operation | 89 | 89 | 0 | 0 | 0 | 89 | 0 | 89 | 1036 / 2081 | 5301 | 1932 / 3917 | 6416 | 0 | 1 | 3789 | 137 |
| 2.10.5 | python_symbol | 1355 | 1295 | 60 | 1355 | 0 | 0 | 115 | 1296 | 58 / 553 | 5643 | 176 / 1247 | 5662 | 0 | 0 | 1751 | 402 |
| 2.10.5 | release_note | 8499 | 8117 | 382 | 612 | 7887 | 0 | 0 | 8129 | 58 / 95 | 28036 | 115 / 161 | 28132 | 2 | 2 | 9624 | 3562 |
| 2.11.0 | configuration | 381 | 362 | 19 | 381 | 0 | 0 | 381 | 362 | 214 / 598 | 1137 | 297 / 684 | 1219 | 0 | 0 | 1246 | 886 |
| 2.11.0 | narrative | 1458 | 1248 | 210 | 1453 | 5 | 0 | 164 | 1266 | 482 / 2947 | 5862 | 548 / 2983 | 5909 | 0 | 0 | 5389 | 6292 |
| 2.11.0 | openapi_operation | 89 | 89 | 0 | 0 | 0 | 89 | 0 | 89 | 1036 / 2081 | 5301 | 1932 / 3917 | 6416 | 0 | 1 | 3789 | 137 |
| 2.11.0 | python_symbol | 1357 | 1297 | 60 | 1357 | 0 | 0 | 115 | 1298 | 58 / 553 | 5643 | 174 / 1247 | 5662 | 0 | 0 | 1756 | 405 |
| 2.11.0 | release_note | 8530 | 8142 | 388 | 622 | 7908 | 0 | 0 | 8154 | 58 / 95 | 28036 | 115 / 162 | 28132 | 2 | 2 | 9708 | 3614 |
| 3.0.6 | configuration | 315 | 294 | 21 | 315 | 0 | 0 | 315 | 294 | 231 / 573 | 1040 | 319 / 665 | 1114 | 0 | 0 | 1070 | 780 |
| 3.0.6 | narrative | 1323 | 1177 | 146 | 1314 | 9 | 0 | 152 | 1188 | 480 / 2678 | 5737 | 551 / 2717 | 5834 | 0 | 0 | 4301 | 5070 |
| 3.0.6 | openapi_operation | 103 | 103 | 0 | 0 | 0 | 103 | 0 | 103 | 1160 / 2743 | 4966 | 1975 / 3250 | 5537 | 0 | 0 | 3831 | 189 |
| 3.0.6 | python_symbol | 538 | 510 | 28 | 538 | 0 | 0 | 68 | 510 | 87 / 516 | 2090 | 144 / 561 | 2126 | 0 | 0 | 786 | 249 |
| 3.0.6 | release_note | 2807 | 2617 | 190 | 273 | 2534 | 0 | 0 | 2617 | 60 / 112 | 5890 | 130 / 184 | 5958 | 0 | 0 | 4181 | 1342 |
| 3.1.7 | configuration | 295 | 275 | 20 | 295 | 0 | 0 | 295 | 275 | 244 / 602 | 1040 | 332 / 693 | 1114 | 0 | 0 | 1042 | 771 |
| 3.1.7 | narrative | 1441 | 1292 | 149 | 1432 | 9 | 0 | 155 | 1305 | 494 / 2771 | 5892 | 562 / 2789 | 5992 | 0 | 0 | 5060 | 5894 |
| 3.1.7 | openapi_operation | 112 | 112 | 0 | 0 | 0 | 112 | 0 | 118 | 1300 / 3849 | 5541 | 2168 / 3886 | 6083 | 0 | 3 | 4359 | 205 |
| 3.1.7 | python_symbol | 522 | 494 | 28 | 522 | 0 | 0 | 68 | 494 | 88 / 544 | 2090 | 148 / 631 | 2126 | 0 | 0 | 766 | 248 |
| 3.1.7 | release_note | 3442 | 3213 | 229 | 335 | 3107 | 0 | 0 | 3213 | 61 / 112 | 5890 | 127 / 184 | 5958 | 0 | 0 | 5209 | 1570 |
| 3.2.1 | configuration | 320 | 299 | 21 | 320 | 0 | 0 | 320 | 299 | 268 / 783 | 1542 | 352 / 864 | 1608 | 0 | 0 | 1160 | 866 |
| 3.2.1 | narrative | 1603 | 1444 | 159 | 1593 | 10 | 0 | 170 | 1460 | 505 / 2751 | 7465 | 569 / 2785 | 7574 | 2 | 2 | 6075 | 7000 |
| 3.2.1 | openapi_operation | 114 | 114 | 0 | 0 | 0 | 114 | 0 | 125 | 1351 / 3148 | 4184 | 2246 / 3703 | 4511 | 0 | 0 | 4479 | 208 |
| 3.2.1 | python_symbol | 518 | 490 | 28 | 518 | 0 | 0 | 69 | 490 | 90 / 598 | 2090 | 152 / 681 | 2126 | 0 | 0 | 761 | 247 |
| 3.2.1 | release_note | 3875 | 3629 | 246 | 379 | 3496 | 0 | 0 | 3629 | 63 / 120 | 5890 | 127 / 188 | 5958 | 0 | 0 | 6154 | 1977 |
| 3.3.1 | configuration | 356 | 331 | 25 | 356 | 0 | 0 | 356 | 331 | 287 / 814 | 1686 | 365 / 904 | 1756 | 0 | 0 | 1332 | 1007 |
| 3.3.1 | narrative | 1839 | 1660 | 179 | 1825 | 14 | 0 | 488 | 1689 | 545 / 2965 | 9543 | 602 / 3025 | 9652 | 2 | 2 | 8336 | 9418 |
| 3.3.1 | openapi_operation | 132 | 132 | 0 | 0 | 0 | 132 | 0 | 150 | 1383 / 3174 | 4578 | 2187 / 3995 | 4713 | 0 | 0 | 5260 | 269 |
| 3.3.1 | python_symbol | 633 | 602 | 31 | 633 | 0 | 0 | 78 | 602 | 99 / 855 | 2090 | 169 / 956 | 2126 | 0 | 0 | 1149 | 520 |
| 3.3.1 | release_note | 4635 | 4369 | 266 | 412 | 4223 | 0 | 0 | 4369 | 65 / 117 | 5962 | 127 / 184 | 6030 | 0 | 1 | 7610 | 2509 |
| 3.4.0 | configuration | 370 | 345 | 25 | 370 | 0 | 0 | 370 | 345 | 310 / 905 | 2327 | 396 / 996 | 2400 | 0 | 0 | 1478 | 1140 |
| 3.4.0 | narrative | 2019 | 1832 | 187 | 2005 | 14 | 0 | 546 | 1869 | 609 / 3002 | 14531 | 679 / 3059 | 14558 | 3 | 3 | 10553 | 11770 |
| 3.4.0 | openapi_operation | 138 | 138 | 0 | 0 | 0 | 138 | 0 | 157 | 1525 / 3206 | 5378 | 2643 / 3995 | 5923 | 0 | 0 | 5848 | 292 |
| 3.4.0 | python_symbol | 683 | 652 | 31 | 683 | 0 | 0 | 81 | 652 | 98 / 843 | 2350 | 167 / 950 | 2372 | 0 | 0 | 1224 | 545 |
| 3.4.0 | release_note | 5425 | 5148 | 277 | 455 | 4970 | 0 | 0 | 5148 | 65 / 115 | 5962 | 126 / 182 | 6030 | 0 | 1 | 8823 | 2921 |
| 3.4.1 | configuration | 371 | 346 | 25 | 371 | 0 | 0 | 371 | 346 | 313 / 906 | 2327 | 397 / 999 | 2400 | 0 | 0 | 1485 | 1146 |
| 3.4.1 | narrative | 2021 | 1834 | 187 | 2007 | 14 | 0 | 548 | 1875 | 614 / 3012 | 14531 | 686 / 3067 | 14558 | 3 | 3 | 10662 | 11883 |
| 3.4.1 | openapi_operation | 138 | 138 | 0 | 0 | 0 | 138 | 0 | 158 | 1525 / 3151 | 5378 | 2634 / 3995 | 5923 | 0 | 0 | 5858 | 305 |
| 3.4.1 | python_symbol | 684 | 653 | 31 | 684 | 0 | 0 | 81 | 653 | 98 / 843 | 2350 | 167 / 950 | 2372 | 0 | 0 | 1225 | 545 |
| 3.4.1 | release_note | 5596 | 5314 | 282 | 460 | 5136 | 0 | 0 | 5314 | 65 / 116 | 5962 | 126 / 182 | 6030 | 0 | 1 | 9109 | 3034 |

Chunk lengths are PostgreSQL characters. The local and indexed statistics
use discrete percentiles over stored chunks, so p50 is the first observed
size at or above the halfway rank. 14 chunks exceeded 6,000 local
characters and 22 exceeded 6,000 indexed characters. The largest
was a historical Google provider change, at 28,036 local and 28,132
indexed characters in 2.10.5 and 2.11.0. A second atomic block in both
releases, “Logging update,” has 6,169 local characters. Later narrative
oversized cases and their diagnostic counts are included below. An
indexed-only overage includes attributed context or rendering overhead
and does not imply an oversized local-block diagnostic.

| version | duplicate_anchor_sites | heading_or_symbol_fallback | release_entry_fallback | unexplained | ownership | oversized |
| --- | --- | --- | --- | --- | --- | --- |
| 2.10.5 | 0 | 0 | 7858 | 0 | 0 | 2 |
| 2.11.0 | 0 | 0 | 7879 | 0 | 0 | 2 |
| 3.0.6 | 0 | 0 | 2515 | 0 | 0 | 0 |
| 3.1.7 | 0 | 0 | 3082 | 0 | 0 | 0 |
| 3.2.1 | 0 | 0 | 3471 | 0 | 0 | 2 |
| 3.3.1 | 0 | 0 | 4198 | 0 | 0 | 2 |
| 3.4.0 | 0 | 0 | 4945 | 0 | 0 | 3 |
| 3.4.1 | 0 | 0 | 5111 | 0 | 0 | 3 |

## Reconciliation with the extraction checkpoints

| version | options | symbols | api_page_symbols | change_entries | operations |
| --- | --- | --- | --- | --- | --- |
| 2.10.5 | 360 | 1355 | 1345 | 8094 | 89 |
| 2.11.0 | 362 | 1357 | 1347 | 8119 | 89 |
| 3.0.6 | 294 | 538 | 532 | 2599 | 103 |
| 3.1.7 | 275 | 522 | 512 | 3189 | 112 |
| 3.2.1 | 299 | 518 | 508 | 3605 | 114 |
| 3.3.1 | 331 | 633 | 623 | 4345 | 132 |
| 3.4.0 | 345 | 683 | 673 | 5124 | 138 |
| 3.4.1 | 346 | 684 | 674 | 5290 | 138 |

All 2,612 configuration options and all 175 groups match the earlier
reference-page counts. The generated API-page symbol counts also match
exactly. Whole-corpus extraction adds 76 symbols from other pages, notably
function definitions in `administration-and-deployment/cluster-policies`
and `templates-ref`. Release 3.0.6 adds six and each other release adds
ten. The earlier Python report also counted narrative material in its
page-wide chunk totals. The type-specific table above counts only
chunks owned by Python symbols.

The dedicated release-note pages reproduce the prior direct-entry and
titled-change counts. The integrated change entries match those counts
in every release. The prior page-wide chunk totals include surrounding
narrative, which the type breakdown attributes to its owning units.

| version | direct_notes | titled_notes | categories | subject_releases | config_groups |
| --- | --- | --- | --- | --- | --- |
| 2.10.5 | 7858 | 236 | 304 | 72 | 19 |
| 2.11.0 | 7879 | 240 | 309 | 73 | 19 |
| 3.0.6 | 2515 | 84 | 153 | 35 | 21 |
| 3.1.7 | 3082 | 107 | 184 | 43 | 20 |
| 3.2.1 | 3471 | 134 | 198 | 46 | 21 |
| 3.3.1 | 4198 | 147 | 214 | 50 | 25 |
| 3.4.0 | 4945 | 179 | 223 | 52 | 25 |
| 3.4.1 | 5111 | 179 | 227 | 53 | 25 |

All 915 OpenAPI operations and 989 chunks match the earlier independent
647-path and 915-operation inventory. All 6,260 authored references
resolved. Six records marked cycle edges and expansion stopped at those
edges. Authored-site counts and operation-level expansion uses have
different denominators.

| version | paths | authored_refs | resolved | cycles | referenced_components | unused_components |
| --- | --- | --- | --- | --- | --- | --- |
| 2.10.5 | 62 | 701 | 701 | 0 | 158 | 5 |
| 2.11.0 | 62 | 701 | 701 | 0 | 158 | 5 |
| 3.0.6 | 75 | 629 | 629 | 0 | 126 | 0 |
| 3.1.7 | 81 | 698 | 698 | 0 | 144 | 0 |
| 3.2.1 | 82 | 717 | 717 | 0 | 147 | 0 |
| 3.3.1 | 91 | 840 | 840 | 0 | 170 | 0 |
| 3.4.0 | 97 | 987 | 987 | 3 | 207 | 0 |
| 3.4.1 | 97 | 987 | 987 | 3 | 208 | 0 |

| version | wrappers | summaries | budget_limited |
| --- | --- | --- | --- |
| 2.10.5 | 525 | 178 | 2 |
| 2.11.0 | 525 | 178 | 2 |
| 3.0.6 | 0 | 316 | 2 |
| 3.1.7 | 0 | 340 | 5 |
| 3.2.1 | 0 | 347 | 1 |
| 3.3.1 | 0 | 403 | 1 |
| 3.4.0 | 0 | 421 | 2 |
| 3.4.1 | 0 | 421 | 2 |

The operation reference metadata records 1,050 wrapper expansions and
17 budget-limited uses. A partial schema summary can emit a summary block
while the corresponding reference status records the budget limit. The
summary-status count therefore differs from the earlier summary-block count.

## Coverage and zero outputs

The stored ledger contains 179,555 extracted
records, 2,498 exclusions, and
275 unsupported records. It contains
zero failed records. These are diagnostic ledger records at source
locators, and include both substantive content and informational events.

| version | kind | outcome | count | substantive |
| --- | --- | --- | --- | --- |
| 2.10.5 | html | excluded | 369 | 369 |
| 2.10.5 | html | extracted | 28143 | 20285 |
| 2.10.5 | html | unsupported | 46 | 46 |
| 2.10.5 | openapi | excluded | 6 | 0 |
| 2.10.5 | openapi | extracted | 1011 | 790 |
| 2.10.5 | openapi | unsupported | 4 | 4 |
| 2.11.0 | html | excluded | 370 | 370 |
| 2.11.0 | html | extracted | 28242 | 20363 |
| 2.11.0 | html | unsupported | 46 | 46 |
| 2.11.0 | openapi | excluded | 6 | 0 |
| 2.11.0 | openapi | extracted | 1011 | 790 |
| 2.11.0 | openapi | unsupported | 4 | 4 |
| 3.0.6 | html | excluded | 252 | 252 |
| 3.0.6 | html | extracted | 13801 | 11286 |
| 3.0.6 | html | unsupported | 3 | 3 |
| 3.0.6 | openapi | extracted | 935 | 732 |
| 3.1.7 | html | excluded | 259 | 259 |
| 3.1.7 | html | extracted | 15570 | 12488 |
| 3.1.7 | html | unsupported | 3 | 3 |
| 3.1.7 | openapi | extracted | 1037 | 810 |
| 3.2.1 | html | excluded | 271 | 271 |
| 3.2.1 | html | extracted | 17256 | 13785 |
| 3.2.1 | html | unsupported | 3 | 3 |
| 3.2.1 | openapi | extracted | 1062 | 831 |
| 3.3.1 | html | excluded | 310 | 310 |
| 3.3.1 | html | extracted | 20351 | 16153 |
| 3.3.1 | html | unsupported | 3 | 3 |
| 3.3.1 | openapi | extracted | 1235 | 972 |
| 3.4.0 | html | excluded | 327 | 327 |
| 3.4.0 | html | extracted | 23325 | 18380 |
| 3.4.0 | html | unsupported | 78 | 78 |
| 3.4.0 | openapi | extracted | 1431 | 1125 |
| 3.4.1 | html | excluded | 328 | 328 |
| 3.4.1 | html | extracted | 23713 | 18602 |
| 3.4.1 | html | unsupported | 85 | 85 |
| 3.4.1 | openapi | extracted | 1432 | 1125 |

`unsupported-tag:label` has 227 findings. Sphinx design tab labels
such as `@task.bash` and `BashOperator` are preserved as recovered evidence
but lack a typed label representation. `unsupported-tag:object` has 26
findings, including embedded Graphviz diagrams. The datasets or asset
scheduling pages carry graph fallback text such as
`graph dataset_event_timeline` or `graph asset_event_timeline`. Review
these together with the surrounding indexed blocks before deciding
their disposition. The 14 viewer deferrals all have a same-snapshot
association to a specification that produced searchable operations.
They remain substantive coverage findings pending review. The eight
OpenAPI reference-sibling findings remain separately reviewable.

No same extraction and source block locator was owned by multiple units.
There were zero unexplained candidate diagnostics and zero searchable
units without chunks. The 4,159 context-only units intentionally produce
zero chunks. There are 30 zero-chunk HTML revisions and zero zero-chunk
OpenAPI revisions. The 14 confirmed viewer shells and 16 generated API
stubs explain the zero-chunk revisions by their stored coverage and
context-only state. These checks cover stored locators and the
extractors' coverage accounting.

### Substantive findings by revision

| version | source_kind | revision_id | source | category | count | representative_locator |
| --- | --- | --- | --- | --- | --- | --- |
| 2.10.5 | html | 1472 | authoring-and-scheduling/datasets | unsupported-tag:object | 1 | /section[0]/section[5]/div[1]/object[0] |
| 2.10.5 | html | 1519 | howto/operator/bash | unsupported-tag:label | 20 | /section[0]/div[1]/label[0] |
| 2.10.5 | html | 1524 | howto/operator/python | unsupported-tag:label | 22 | /section[0]/div[1]/label[0] |
| 2.10.5 | html | 1570 | stable-rest-api-ref | deferred-openapi-viewer | 1 | /redoc[0] |
| 2.10.5 | html | 1578 | tutorial/taskflow | unsupported-tag:label | 2 | /section[0]/section[14]/div[1]/label[0] |
| 2.10.5 | openapi | 16 | https://airflow.apache.org/docs/apache-airflow/2.10.5/_specs/v1.yaml | unsupported-reference-siblings | 4 | #/components/schemas/ActionResource/properties/action/%24ref |
| 2.11.0 | html | 1226 | authoring-and-scheduling/datasets | unsupported-tag:object | 1 | /section[0]/section[5]/div[1]/object[0] |
| 2.11.0 | html | 1273 | howto/operator/bash | unsupported-tag:label | 20 | /section[0]/div[1]/label[0] |
| 2.11.0 | html | 1278 | howto/operator/python | unsupported-tag:label | 22 | /section[0]/div[1]/label[0] |
| 2.11.0 | html | 1324 | stable-rest-api-ref | deferred-openapi-viewer | 1 | /redoc[0] |
| 2.11.0 | html | 1332 | tutorial/taskflow | unsupported-tag:label | 2 | /section[0]/section[14]/div[1]/label[0] |
| 2.11.0 | openapi | 15 | https://airflow.apache.org/docs/apache-airflow/2.11.0/_specs/v1.yaml | unsupported-reference-siblings | 4 | #/components/schemas/ActionResource/properties/action/%24ref |
| 3.0.6 | html | 982 | authoring-and-scheduling/asset-scheduling | unsupported-tag:object | 1 | /section[0]/section[2]/div[1]/object[0] |
| 3.0.6 | html | 998 | core-concepts/auth-manager/simple/sam-token-api-ref | deferred-openapi-viewer | 1 | /redoc[0] |
| 3.0.6 | html | 1078 | stable-rest-api-ref | deferred-openapi-viewer | 1 | /redoc[0] |
| 3.1.7 | html | 778 | authoring-and-scheduling/asset-scheduling | unsupported-tag:object | 1 | /section[0]/section[2]/div[1]/object[0] |
| 3.1.7 | html | 794 | core-concepts/auth-manager/simple/sam-token-api-ref | deferred-openapi-viewer | 1 | /redoc[0] |
| 3.1.7 | html | 880 | stable-rest-api-ref | deferred-openapi-viewer | 1 | /redoc[0] |
| 3.2.1 | html | 571 | authoring-and-scheduling/asset-scheduling | unsupported-tag:object | 1 | /section[0]/section[2]/div[1]/object[0] |
| 3.2.1 | html | 587 | core-concepts/auth-manager/simple/sam-token-api-ref | deferred-openapi-viewer | 1 | /redoc[0] |
| 3.2.1 | html | 676 | stable-rest-api-ref | deferred-openapi-viewer | 1 | /redoc[0] |
| 3.3.1 | html | 351 | authoring-and-scheduling/asset-scheduling | unsupported-tag:object | 1 | /section[0]/section[2]/div[1]/object[0] |
| 3.3.1 | html | 372 | core-concepts/auth-manager/simple/sam-token-api-ref | deferred-openapi-viewer | 1 | /section[0]/div[0] |
| 3.3.1 | html | 467 | stable-rest-api-ref | deferred-openapi-viewer | 1 | /section[0]/div[0] |
| 3.4.0 | html | 113 | authoring-and-scheduling/asset-scheduling | unsupported-tag:object | 1 | /section[0]/section[2]/div[1]/object[0] |
| 3.4.0 | html | 126 | authoring-and-scheduling/loops | unsupported-tag:label | 14 | /section[0]/section[0]/div[1]/label[0] |
| 3.4.0 | html | 138 | core-concepts/auth-manager/simple/sam-token-api-ref | deferred-openapi-viewer | 1 | /section[0]/div[0] |
| 3.4.0 | html | 161 | database-erd-ref | unsupported-tag:object | 1 | /section[0]/object[0] |
| 3.4.0 | html | 221 | security/jwt_token_authentication | unsupported-tag:object | 4 | /section[0]/section[0]/object[0] |
| 3.4.0 | html | 230 | security/security_model | unsupported-tag:object | 2 | /section[0]/section[6]/object[0] |
| 3.4.0 | html | 234 | stable-rest-api-ref | deferred-openapi-viewer | 1 | /section[0]/div[0] |
| 3.4.0 | html | 235 | start | unsupported-tag:label | 2 | /section[0]/section[1]/div[0]/label[0] |
| 3.4.0 | html | 244 | ui | unsupported-tag:label | 52 | /section[0]/section[0]/div[0]/label[0] |
| 3.4.1 | html | 1689 | authoring-and-scheduling/asset-scheduling | unsupported-tag:object | 1 | /section[0]/section[2]/div[1]/object[0] |
| 3.4.1 | html | 1699 | authoring-and-scheduling/language-sdks/index | unsupported-tag:label | 3 | /section[0]/section[0]/div[0]/label[0] |
| 3.4.1 | html | 1702 | authoring-and-scheduling/loops | unsupported-tag:label | 14 | /section[0]/section[0]/div[1]/label[0] |
| 3.4.1 | html | 1714 | core-concepts/auth-manager/simple/sam-token-api-ref | deferred-openapi-viewer | 1 | /section[0]/div[0] |
| 3.4.1 | html | 1734 | core-concepts/tasks | unsupported-tag:object | 4 | /section[0]/section[1]/section[0]/a[0]/object[0] |
| 3.4.1 | html | 1737 | database-erd-ref | unsupported-tag:object | 1 | /section[0]/a[0]/object[0] |
| 3.4.1 | html | 1797 | security/jwt_token_authentication | unsupported-tag:object | 4 | /section[0]/section[0]/a[0]/object[0] |
| 3.4.1 | html | 1806 | security/security_model | unsupported-tag:object | 2 | /section[0]/section[6]/a[0]/object[0] |
| 3.4.1 | html | 1810 | stable-rest-api-ref | deferred-openapi-viewer | 1 | /section[0]/div[0] |
| 3.4.1 | html | 1811 | start | unsupported-tag:label | 2 | /section[0]/section[1]/div[0]/label[0] |
| 3.4.1 | html | 1820 | ui | unsupported-tag:label | 52 | /section[0]/section[0]/div[0]/label[0] |

### OpenAPI 3.0 reference-sibling evidence

The historical revision IDs are 16 and 15. Both contain the same four
occurrence pointers. The recovered sibling names distinguish
`type` and `description` on the two ActionResource properties from
`nullable` on the two DAGDetail properties.

| Release | Revision | Occurrence pointer | Authored sibling keys |
| --- | --- | --- | --- |
| 2.10.5 | 16 | #/components/schemas/ActionResource/properties/action/%24ref | ["type", "description"] |
| 2.10.5 | 16 | #/components/schemas/ActionResource/properties/resource/%24ref | ["type", "description"] |
| 2.10.5 | 16 | #/components/schemas/DAGDetail/allOf/1/properties/dag_run_timeout/%24ref | ["nullable"] |
| 2.10.5 | 16 | #/components/schemas/DAGDetail/allOf/1/properties/timezone/%24ref | ["nullable"] |
| 2.11.0 | 15 | #/components/schemas/ActionResource/properties/action/%24ref | ["type", "description"] |
| 2.11.0 | 15 | #/components/schemas/ActionResource/properties/resource/%24ref | ["type", "description"] |
| 2.11.0 | 15 | #/components/schemas/DAGDetail/allOf/1/properties/dag_run_timeout/%24ref | ["nullable"] |
| 2.11.0 | 15 | #/components/schemas/DAGDetail/allOf/1/properties/timezone/%24ref | ["nullable"] |

### Zero-chunk sources

| version | source_kind | revision_id | source | units | searchable | diagnostic |
| --- | --- | --- | --- | --- | --- | --- |
| 2.10.5 | html | 1335 | _api/airflow/decorators/bash/index | 1 | 0 | documented-next-prev-pager |
| 2.10.5 | html | 1340 | _api/airflow/decorators/external_python/index | 1 | 0 | documented-next-prev-pager |
| 2.10.5 | html | 1343 | _api/airflow/decorators/python_virtualenv/index | 1 | 0 | documented-next-prev-pager |
| 2.10.5 | html | 1346 | _api/airflow/decorators/short_circuit/index | 1 | 0 | documented-next-prev-pager |
| 2.10.5 | html | 1389 | _api/airflow/example_dags/example_workday_timetable/index | 1 | 0 | documented-next-prev-pager |
| 2.10.5 | html | 1570 | stable-rest-api-ref | 0 | 0 | deferred-openapi-viewer |
| 2.11.0 | html | 1089 | _api/airflow/decorators/bash/index | 1 | 0 | documented-next-prev-pager |
| 2.11.0 | html | 1094 | _api/airflow/decorators/external_python/index | 1 | 0 | documented-next-prev-pager |
| 2.11.0 | html | 1097 | _api/airflow/decorators/python_virtualenv/index | 1 | 0 | documented-next-prev-pager |
| 2.11.0 | html | 1100 | _api/airflow/decorators/short_circuit/index | 1 | 0 | documented-next-prev-pager |
| 2.11.0 | html | 1143 | _api/airflow/example_dags/example_workday_timetable/index | 1 | 0 | documented-next-prev-pager |
| 2.11.0 | html | 1324 | stable-rest-api-ref | 0 | 0 | deferred-openapi-viewer |
| 3.0.6 | html | 920 | _api/airflow/example_dags/example_workday_timetable/index | 1 | 0 | documented-next-prev-pager |
| 3.0.6 | html | 998 | core-concepts/auth-manager/simple/sam-token-api-ref | 0 | 0 | deferred-openapi-viewer |
| 3.0.6 | html | 1078 | stable-rest-api-ref | 0 | 0 | deferred-openapi-viewer |
| 3.1.7 | html | 716 | _api/airflow/example_dags/example_workday_timetable/index | 1 | 0 | documented-next-prev-pager |
| 3.1.7 | html | 794 | core-concepts/auth-manager/simple/sam-token-api-ref | 0 | 0 | deferred-openapi-viewer |
| 3.1.7 | html | 880 | stable-rest-api-ref | 0 | 0 | deferred-openapi-viewer |
| 3.2.1 | html | 509 | _api/airflow/example_dags/example_workday_timetable/index | 1 | 0 | documented-next-prev-pager |
| 3.2.1 | html | 587 | core-concepts/auth-manager/simple/sam-token-api-ref | 0 | 0 | deferred-openapi-viewer |
| 3.2.1 | html | 676 | stable-rest-api-ref | 0 | 0 | deferred-openapi-viewer |
| 3.3.1 | html | 283 | _api/airflow/example_dags/example_workday_timetable/index | 1 | 0 | documented-next-prev-pager |
| 3.3.1 | html | 372 | core-concepts/auth-manager/simple/sam-token-api-ref | 1 | 0 | deferred-openapi-viewer, documented-next-prev-pager |
| 3.3.1 | html | 467 | stable-rest-api-ref | 1 | 0 | deferred-openapi-viewer, documented-next-prev-pager |
| 3.4.0 | html | 44 | _api/airflow/example_dags/example_workday_timetable/index | 1 | 0 | documented-next-prev-pager |
| 3.4.0 | html | 138 | core-concepts/auth-manager/simple/sam-token-api-ref | 1 | 0 | deferred-openapi-viewer, documented-next-prev-pager |
| 3.4.0 | html | 234 | stable-rest-api-ref | 1 | 0 | deferred-openapi-viewer, documented-next-prev-pager |
| 3.4.1 | html | 1620 | _api/airflow/example_dags/example_workday_timetable/index | 1 | 0 | documented-next-prev-pager |
| 3.4.1 | html | 1714 | core-concepts/auth-manager/simple/sam-token-api-ref | 1 | 0 | deferred-openapi-viewer, documented-next-prev-pager |
| 3.4.1 | html | 1810 | stable-rest-api-ref | 1 | 0 | deferred-openapi-viewer, documented-next-prev-pager |

## Physical storage

The database measured **865,680,407 bytes** after generation construction,
an increase of 418,242,560 bytes from baseline. The retrieval table total
was **416,980,992 bytes**. The database-wide change also includes other
objects and normal PostgreSQL activity. Main heap excludes auxiliary
forks. Table total includes all forks, indexes, and TOAST.

| relname | heap_main | indexes | toast_with_index | total |
| --- | --- | --- | --- | --- |
| retrieval_block | 102498304 | 12771328 | 4939776 | 120266752 |
| retrieval_chunk | 23027712 | 5341184 | 892928 | 29294592 |
| retrieval_chunk_slice | 26157056 | 10133504 | 8192 | 36331520 |
| retrieval_coverage | 51978240 | 48840704 | 65536 | 100925440 |
| retrieval_coverage_exception | 0 | 16384 | 8192 | 24576 |
| retrieval_evaluation | 0 | 8192 | 8192 | 16384 |
| retrieval_evaluation_hit | 0 | 8192 | 8192 | 16384 |
| retrieval_evaluation_query | 0 | 8192 | 8192 | 16384 |
| retrieval_extraction | 278528 | 245760 | 8192 | 565248 |
| retrieval_extraction_attempt | 278528 | 57344 | 8192 | 376832 |
| retrieval_extraction_profile | 8192 | 49152 | 8192 | 65536 |
| retrieval_generation | 8192 | 49152 | 204800 | 262144 |
| retrieval_generation_member | 81920 | 73728 | 0 | 188416 |
| retrieval_identifier | 31055872 | 12713984 | 8192 | 43810816 |
| retrieval_literal | 14819328 | 10362880 | 139264 | 25354240 |
| retrieval_publication | 0 | 8192 | 0 | 8192 |
| retrieval_schema_installation | 8192 | 16384 | 0 | 24576 |
| retrieval_search_profile | 0 | 16384 | 8192 | 24576 |
| retrieval_shared_body | 0 | 8192 | 0 | 8192 |
| retrieval_unit | 43671552 | 15630336 | 57344 | 59400192 |

### Index allocations

| table_name | index_name | bytes |
| --- | --- | --- |
| retrieval_block | retrieval_block_id_extraction_id_key | 4710400 |
| retrieval_block | retrieval_block_owner_id_ordinal_key | 4710400 |
| retrieval_block | retrieval_block_pkey | 3350528 |
| retrieval_chunk | retrieval_chunk_id_extraction_id_key | 1966080 |
| retrieval_chunk | retrieval_chunk_pkey | 1409024 |
| retrieval_chunk | retrieval_chunk_unit_id_ordinal_key | 1966080 |
| retrieval_chunk_slice | retrieval_chunk_slice_pkey | 10133504 |
| retrieval_coverage | retrieval_coverage_extraction_id_locator_diagnostic_key_key | 25731072 |
| retrieval_coverage | retrieval_coverage_id_evidence_digest_key | 18989056 |
| retrieval_coverage | retrieval_coverage_pkey | 4120576 |
| retrieval_coverage_exception | retrieval_coverage_exception_pkey | 8192 |
| retrieval_coverage_exception | retrieval_exception_coverage | 8192 |
| retrieval_evaluation | retrieval_evaluation_pkey | 8192 |
| retrieval_evaluation_hit | retrieval_evaluation_hit_pkey | 8192 |
| retrieval_evaluation_query | retrieval_evaluation_query_pkey | 8192 |
| retrieval_extraction | retrieval_extraction_attempt_id_key | 57344 |
| retrieval_extraction | retrieval_extraction_pkey | 57344 |
| retrieval_extraction | retrieval_extraction_profile_id_html_revision_id_key | 81920 |
| retrieval_extraction | retrieval_extraction_profile_id_openapi_revision_id_key | 49152 |
| retrieval_extraction_attempt | retrieval_extraction_attempt_pkey | 57344 |
| retrieval_extraction_profile | retrieval_extraction_profile_fingerprint_key | 16384 |
| retrieval_extraction_profile | retrieval_extraction_profile_id_kind_key | 16384 |
| retrieval_extraction_profile | retrieval_extraction_profile_pkey | 16384 |
| retrieval_generation | retrieval_generation_history | 16384 |
| retrieval_generation | retrieval_generation_id_version_id_key | 16384 |
| retrieval_generation | retrieval_generation_pkey | 16384 |
| retrieval_generation_member | retrieval_generation_member_pkey | 73728 |
| retrieval_identifier | retrieval_identifier_lookup | 3325952 |
| retrieval_identifier | retrieval_identifier_pkey | 3907584 |
| retrieval_identifier | retrieval_identifier_unit_id_ordinal_key | 5480448 |
| retrieval_literal | retrieval_literal_pkey | 10362880 |
| retrieval_publication | retrieval_publication_pkey | 8192 |
| retrieval_schema_installation | retrieval_schema_installation_pkey | 16384 |
| retrieval_search_profile | retrieval_search_profile_fingerprint_key | 8192 |
| retrieval_search_profile | retrieval_search_profile_pkey | 8192 |
| retrieval_shared_body | retrieval_shared_body_pkey | 8192 |
| retrieval_unit | retrieval_unit_extraction | 606208 |
| retrieval_unit | retrieval_unit_extraction_id_ordinal_key | 2088960 |
| retrieval_unit | retrieval_unit_extraction_id_unit_key_key | 8749056 |
| retrieval_unit | retrieval_unit_id_extraction_id_key | 2088960 |
| retrieval_unit | retrieval_unit_parent | 598016 |
| retrieval_unit | retrieval_unit_pkey | 1499136 |

### Oversized-block locations

| Release | Source | Diagnostic count | Representative locator |
| --- | --- | --- | --- |
| 2.10.5 | release_notes | 2 | /section[0]/section[49]/section[0]/section[19]/section[2] |
| 2.11.0 | release_notes | 2 | /section[0]/section[50]/section[0]/section[19]/section[2] |
| 3.2.1 | security/security_model | 2 | /section[0]/section[5]/section[0]/dl[0] |
| 3.3.1 | security/security_model | 2 | /section[0]/section[6]/section[1]/dl[0] |
| 3.4.0 | database-erd-ref | 1 | /section[0]/object[0] |
| 3.4.0 | security/security_model | 2 | /section[0]/section[6]/section[1]/dl[0] |
| 3.4.1 | database-erd-ref | 1 | /section[0]/#text[3] |
| 3.4.1 | security/security_model | 2 | /section[0]/section[6]/section[1]/dl[0] |

### Selected exact identifier counts

| version | kind | occurrences |
| --- | --- | --- |
| 2.10.5 | configuration_key | 360 |
| 2.10.5 | environment_variable | 326 |
| 2.10.5 | github_issue | 3 |
| 2.10.5 | github_pull_request | 12 |
| 2.10.5 | github_reference | 6151 |
| 2.10.5 | operation_id | 89 |
| 2.11.0 | configuration_key | 362 |
| 2.11.0 | environment_variable | 328 |
| 2.11.0 | github_issue | 3 |
| 2.11.0 | github_pull_request | 12 |
| 2.11.0 | github_reference | 6183 |
| 2.11.0 | operation_id | 89 |
| 3.0.6 | configuration_key | 294 |
| 3.0.6 | environment_variable | 297 |
| 3.0.6 | github_issue | 1 |
| 3.0.6 | github_pull_request | 1 |
| 3.0.6 | github_reference | 2852 |
| 3.0.6 | operation_id | 103 |
| 3.1.7 | configuration_key | 275 |
| 3.1.7 | environment_variable | 292 |
| 3.1.7 | github_issue | 4 |
| 3.1.7 | github_pull_request | 1 |
| 3.1.7 | github_reference | 3654 |
| 3.1.7 | operation_id | 112 |
| 3.2.1 | configuration_key | 299 |
| 3.2.1 | environment_variable | 311 |
| 3.2.1 | github_issue | 4 |
| 3.2.1 | github_pull_request | 1 |
| 3.2.1 | github_reference | 4194 |
| 3.2.1 | operation_id | 114 |
| 3.3.1 | configuration_key | 331 |
| 3.3.1 | environment_variable | 342 |
| 3.3.1 | github_issue | 5 |
| 3.3.1 | github_pull_request | 1 |
| 3.3.1 | github_reference | 5118 |
| 3.3.1 | operation_id | 132 |
| 3.4.0 | configuration_key | 345 |
| 3.4.0 | environment_variable | 356 |
| 3.4.0 | github_issue | 6 |
| 3.4.0 | github_pull_request | 2 |
| 3.4.0 | github_reference | 5918 |
| 3.4.0 | operation_id | 138 |
| 3.4.1 | configuration_key | 346 |
| 3.4.1 | environment_variable | 357 |
| 3.4.1 | github_issue | 6 |
| 3.4.1 | github_pull_request | 2 |
| 3.4.1 | github_reference | 6091 |
| 3.4.1 | operation_id | 138 |

## Reproduce the database audit

Run the read-only selection and aggregate queries against the intended
`repository_intelligence` database with `psql -X -w -v ON_ERROR_STOP=1`.
The detailed queries use a session-local view. Run them in the same
session and close it after reporting. Membership and publication views
are the ones consumed by the storage layer.

```sql
WITH a AS (
 SELECT DISTINCT ON (v.id) v.version,r.id
 FROM documentation_versions v JOIN documentation_acquisition_runs r ON r.version_id=v.id
 WHERE v.package='apache-airflow' AND r.status='success' AND r.includes_openapi
 ORDER BY v.id,r.completed_at DESC,r.id DESC
)
SELECT a.version,a.id,count(*) FILTER(WHERE e.kind='html') html,
 count(*) FILTER(WHERE e.kind='openapi') openapi
 FROM a LEFT JOIN retrieval_expected_revision e ON e.acquisition_id=a.id
 GROUP BY a.version,a.id ORDER BY string_to_array(a.version,'.')::int[];

CREATE TEMP VIEW audit_base AS SELECT v.version,g.id generation_id,g.acquisition_id,m.extraction_id,
 CASE WHEN e.html_revision_id IS NULL THEN 'openapi' ELSE 'html' END source_kind,
 COALESCE(e.html_revision_id,e.openapi_revision_id) revision_id,
 COALESCE(d.document_path,s.url) source
 FROM retrieval_generation g JOIN documentation_versions v ON v.id=g.version_id
 JOIN retrieval_generation_member m ON m.generation_id=g.id
 JOIN retrieval_extraction e ON e.id=m.extraction_id
 LEFT JOIN documentation_revisions r ON r.id=e.html_revision_id
 LEFT JOIN documentation_documents d ON d.id=r.document_id
 LEFT JOIN documentation_openapi_revisions o ON o.id=e.openapi_revision_id
 LEFT JOIN documentation_openapi_resources s ON s.id=o.resource_id
 WHERE g.manifest_digest IS NOT NULL AND g.acquisition_id IN (23,22,21,20,19,18,33,34);

WITH units AS (
 SELECT b.*,u.id,u.searchable,u.anchor,u.aliases,u.metadata,
 CASE WHEN u.metadata ? 'release_note_role' THEN 'release_note' ELSE u.kind END type
 FROM audit_base b JOIN retrieval_unit u USING(extraction_id)
), chunks AS (
 SELECT u.version,u.type,count(*) chunks,
 percentile_disc(ARRAY[0.5,0.95]) WITHIN GROUP(ORDER BY c.local_length) local_p,
 max(c.local_length) local_max,
 percentile_disc(ARRAY[0.5,0.95]) WITHIN GROUP(ORDER BY c.indexed_length) indexed_p,
 max(c.indexed_length) indexed_max,count(*) FILTER(WHERE c.local_length>6000) over_local,
 count(*) FILTER(WHERE c.indexed_length>6000) over_indexed
 FROM units u JOIN retrieval_chunk c ON c.unit_id=u.id GROUP BY 1,2
), stats AS (
 SELECT version,type,count(*) units,count(*) FILTER(WHERE searchable) searchable,
 count(*) FILTER(WHERE NOT searchable) context_only,count(*) FILTER (WHERE metadata->>'own_anchor' IS NOT NULL) own,
 count(*) FILTER (WHERE metadata->>'own_anchor' IS NULL AND anchor IS NOT NULL) ancestor,
 count(*) FILTER (WHERE anchor IS NULL) no_anchor,sum(cardinality(aliases)) aliases
 FROM units GROUP BY 1,2
), ids AS (
 SELECT version,type,count(*) ids FROM units u JOIN retrieval_identifier i ON i.unit_id=u.id GROUP BY 1,2
), literals AS (
 SELECT version,type,count(*) literals FROM units u JOIN retrieval_literal l ON l.unit_id=u.id GROUP BY 1,2
)
SELECT * FROM stats LEFT JOIN chunks USING(version,type) LEFT JOIN ids USING(version,type) LEFT JOIN literals USING(version,type)
ORDER BY string_to_array(version,'.')::int[],type;

SELECT b.version,
 count(*) FILTER(WHERE u.metadata->>'configuration_role'='option') options,
 count(*) FILTER(WHERE u.kind='python_symbol') symbols,
 count(*) FILTER(WHERE u.kind='python_symbol' AND b.source LIKE '_api/%') api_page_symbols,
 count(*) FILTER(WHERE u.metadata->>'release_note_role' IN ('list_entry','titled_change')) change_entries,
 count(*) FILTER(WHERE u.kind='openapi_operation') operations
 FROM audit_base b JOIN retrieval_unit u USING(extraction_id) GROUP BY 1 ORDER BY string_to_array(b.version,'.')::int[];
SELECT b.version,
 count(*) FILTER(WHERE NOT u.searchable AND NOT EXISTS(SELECT FROM retrieval_chunk c WHERE c.unit_id=u.id)) context_only_zero,
 count(*) FILTER(WHERE u.searchable AND NOT EXISTS(SELECT FROM retrieval_chunk c WHERE c.unit_id=u.id)) searchable_zero,
 count(*) FILTER(WHERE NOT u.searchable AND EXISTS(SELECT FROM retrieval_chunk c WHERE c.unit_id=u.id)) context_only_with_chunks
 FROM audit_base b JOIN retrieval_unit u USING(extraction_id) GROUP BY 1 ORDER BY string_to_array(b.version,'.')::int[];
SELECT b.version,count(*) FROM audit_base b JOIN retrieval_block t USING(extraction_id)
 GROUP BY b.version,t.extraction_id,t.locator HAVING count(DISTINCT t.owner_id)>1;
SELECT b.version, count(*) FILTER(WHERE c.diagnostic_key='path') paths,
 count(*) FILTER(WHERE c.diagnostic_key='reference') refs,
 count(*) FILTER(WHERE c.diagnostic_key='reference' AND detail->>'resolution'='resolved') resolved,
 count(*) FILTER(WHERE c.diagnostic_key='reference' AND detail->>'expansion'='cycle') cycles,
 sum(jsonb_array_length(COALESCE(c.detail->'operation_expansions','[]'::jsonb))) uses
 FROM audit_base b JOIN retrieval_coverage c USING(extraction_id) WHERE b.source_kind='openapi' GROUP BY 1 ORDER BY string_to_array(b.version,'.')::int[];

SELECT b.version,
 count(*) FILTER(WHERE b.source='release_notes' AND u.metadata->>'release_note_role'='list_entry') direct_notes,
 count(*) FILTER(WHERE b.source='release_notes' AND u.metadata->>'release_note_role'='titled_change') titled_notes,
 count(*) FILTER(WHERE b.source='release_notes' AND u.metadata->>'release_note_role'='category') categories,
 count(DISTINCT u.subject_release) FILTER(WHERE b.source='release_notes') subject_releases,
 count(*) FILTER(WHERE u.metadata->>'configuration_role'='group') config_groups
 FROM audit_base b JOIN retrieval_unit u USING(extraction_id) GROUP BY 1 ORDER BY string_to_array(b.version,'.')::int[];
SELECT b.version,COUNT(*) FILTER(WHERE c.diagnostic_key='path') paths,
 COUNT(*) FILTER(WHERE c.diagnostic_key='reference') authored_refs,
 COUNT(*) FILTER(WHERE c.diagnostic_key='reference' AND c.detail->>'resolution'='resolved') resolved,
 COUNT(*) FILTER(WHERE c.diagnostic_key='reference' AND c.detail->>'expansion'='cycle') cycles,
 COUNT(*) FILTER(WHERE c.diagnostic_key='reusable-component' AND c.outcome='extracted') referenced_components,
 COUNT(*) FILTER(WHERE c.diagnostic_key='reusable-component' AND c.outcome='excluded') unused_components
 FROM audit_base b JOIN retrieval_coverage c USING(extraction_id) WHERE b.source_kind='openapi' GROUP BY 1 ORDER BY string_to_array(b.version,'.')::int[];
SELECT b.version,count(*) FILTER(WHERE r->>'expansion'='wrapper') wrappers,
 count(*) FILTER(WHERE r->>'expansion'='schema_summary') summaries,
 count(*) FILTER(WHERE r->>'expansion'='budget_limited') budget_limited
 FROM audit_base b JOIN retrieval_unit u USING(extraction_id)
 CROSS JOIN LATERAL jsonb_array_elements(u.metadata->'references') r
 WHERE b.source_kind='openapi' GROUP BY 1 ORDER BY string_to_array(b.version,'.')::int[];
SELECT b.version,i.kind,count(*) occurrences FROM audit_base b JOIN retrieval_identifier i USING(extraction_id)
 WHERE i.kind IN ('environment_variable','configuration_key','operation_id') OR i.kind LIKE 'github%'
 GROUP BY 1,2 ORDER BY string_to_array(b.version,'.')::int[],i.kind;

SELECT b.version,b.source_kind,b.revision_id,b.source,count(DISTINCT u.id) units,
 count(DISTINCT u.id) FILTER(WHERE u.searchable) searchable,
 (SELECT string_agg(DISTINCT diagnostic_key,', ' ORDER BY diagnostic_key) FROM retrieval_coverage c
  WHERE c.extraction_id=b.extraction_id AND (c.outcome<>'extracted' OR c.diagnostic_key='empty-document')) diagnostic
 FROM audit_base b LEFT JOIN retrieval_unit u USING(extraction_id)
 WHERE NOT EXISTS (SELECT FROM retrieval_chunk c WHERE c.extraction_id=b.extraction_id)
 GROUP BY b.version,b.source_kind,b.revision_id,b.source,b.extraction_id ORDER BY 1,2,3;

SELECT b.version,b.source_kind,b.revision_id,b.source,c.diagnostic_key category,
 count(*),min(c.locator) representative_locator
 FROM audit_base b JOIN retrieval_coverage c USING(extraction_id)
 WHERE c.substantive AND c.outcome IN ('unsupported','failed')
 GROUP BY 1,2,3,4,5 ORDER BY string_to_array(b.version,'.')::int[],b.source_kind,b.revision_id,category;

WITH d AS (
 SELECT v.version,CASE WHEN e.html_revision_id IS NULL THEN 'openapi' ELSE 'html' END AS kind,COALESCE(e.html_revision_id,e.openapi_revision_id) revision,
 c.locator,c.diagnostic_key,c.outcome,c.substantive,c.detail,c.recovered_content,
 regexp_replace(c.diagnostic_key,':.*$','') category
 FROM retrieval_generation g JOIN documentation_versions v ON v.id=g.version_id
 JOIN retrieval_generation_member m ON m.generation_id=g.id
 JOIN retrieval_extraction e ON e.id=m.extraction_id JOIN retrieval_coverage c ON c.extraction_id=e.id
)
SELECT version,kind,outcome,count(*),count(*) FILTER (WHERE substantive) substantive FROM d GROUP BY 1,2,3 ORDER BY 1,2,3;
WITH d AS (
 SELECT v.version,COALESCE(e.html_revision_id,e.openapi_revision_id) revision,CASE WHEN e.html_revision_id IS NULL THEN 'openapi' ELSE 'html' END AS kind,c.locator,
 regexp_replace(c.diagnostic_key,':.*$','') category,c.outcome,c.substantive,
 left(coalesce(c.recovered_content,c.detail)::text,140) evidence
 FROM retrieval_generation g JOIN documentation_versions v ON v.id=g.version_id
 JOIN retrieval_generation_member m ON m.generation_id=g.id JOIN retrieval_extraction e ON e.id=m.extraction_id
 JOIN retrieval_coverage c ON c.extraction_id=e.id
)
SELECT version,category,count(*) findings,count(DISTINCT revision) revisions,
 min(revision||' '||locator||' '||evidence) example FROM d
 WHERE (substantive AND outcome IN('unsupported','failed')) OR category IN('oversized','duplicate-anchor','citation-fallback','logical-key-collision')
 GROUP BY 1,2 ORDER BY 1,2;

SELECT b.version,b.acquisition_id,b.generation_id,b.source_kind,count(*) actual,
 (SELECT count(*) FROM retrieval_expected_revision e WHERE e.acquisition_id=b.acquisition_id AND e.kind=b.source_kind) expected
 FROM audit_base b GROUP BY 1,2,3,4 ORDER BY string_to_array(b.version,'.')::int[],b.source_kind;
SELECT g.id,g.acquisition_id,g.status,g.first_published_at IS NOT NULL published,
 jsonb_array_length(g.validation_detail->'build'->'manifest'->'viewer_associations') associations,
 jsonb_array_length(g.validation_detail->'build'->'manifest'->'viewer_checks') viewers,
 (SELECT count(*) FROM jsonb_array_elements(g.validation_detail->'build'->'manifest'->'viewer_checks') j
  WHERE j->>'confirmed'='true') confirmed,
 g.manifest_digest, round((g.validation_detail->'build'->'metrics'->>'extraction_seconds')::numeric,2) extraction_s,
 round((g.validation_detail->'build'->'metrics'->>'persistence_seconds')::numeric,2) write_s
 FROM retrieval_generation g ORDER BY id;
SELECT status,git_commit,implementation_dirty,count(*) FROM retrieval_extraction_attempt GROUP BY 1,2,3;
SELECT count(*) publications FROM retrieval_publication;
SELECT count(*) exceptions FROM retrieval_coverage_exception;
SELECT version,acquisition_id,generation_id FROM retrieval_current_publication WHERE package='apache-airflow'
 ORDER BY string_to_array(version,'.')::int[];
SELECT pg_database_size(current_database()) db_bytes,
 (SELECT sum(pg_total_relation_size(c.oid)) FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname='public'
 AND c.relkind='r' AND left(c.relname,10)='retrieval_') retrieval_bytes;

SELECT jsonb_build_array(g.id,g.manifest_digest,g.validation_detail->'build'->'digest',
g.validation_detail->'build'->'manifest',
g.validation_detail->'build'->'manifest'->'members' = (
 SELECT jsonb_agg(jsonb_build_array(c.kind,c.revision_id,e.id,e.output_digest) ORDER BY c.kind,c.revision_id)
 FROM retrieval_generation_coverage c JOIN retrieval_extraction e ON e.id=c.extraction_id WHERE c.generation_id=g.id AND c.included)
) FROM retrieval_generation g WHERE g.manifest_digest IS NOT NULL ORDER BY g.id;

SELECT c.relname,pg_relation_size(c.oid) heap_main,
 pg_indexes_size(c.oid) indexes,CASE WHEN c.reltoastrelid=0 THEN 0 ELSE pg_total_relation_size(c.reltoastrelid) END toast_with_index,
 pg_total_relation_size(c.oid) total
 FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
 WHERE n.nspname='public' AND c.relkind='r' AND left(c.relname,10)='retrieval_' ORDER BY 1;
SELECT c.relname AS table_name,i.relname AS index_name,pg_relation_size(i.oid) bytes
 FROM pg_index x JOIN pg_class c ON c.oid=x.indrelid JOIN pg_class i ON i.oid=x.indexrelid
 JOIN pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname='public' AND left(c.relname,10)='retrieval_'
 ORDER BY 1,2;
```

To reproduce the manifest check, select each generation's stored
manifest JSON, rebuild its member array from
`retrieval_generation_coverage` and the joined extraction output digests
ordered by kind and revision ID, and call
`include.repository_intelligence.retrieval_identity.digest_json` on the
stored manifest. Compare against both digest fields. Query Airflow
`DagRun` and `TaskInstance` by the run IDs above for queue-to-finish and
task elapsed times. The build metrics are in
`retrieval_generation.validation_detail->'build'->'metrics'`.

## Coverage investigation and proposed dispositions — 5.5.5.7.9.1

This review traced all 275 substantive findings from generations 1–8
to their immutable coverage rows and pinned HTML or YAML revisions.
The recommendations below are proposals for owner review.

| Diagnostic category | Findings | Representative evidence | Potential retrieval impact | Proposed disposition | Expected regeneration | Remaining limitation |
| --- | ---: | --- | --- | --- | --- | --- |
| `unsupported-tag:label`, instructional alternatives | 95 | `@task.bash` and `BashOperator`, `uv` and `pip`, TypeScript, Java, and Go | A matching label and its example can land in separate passages, or competing alternatives can be flattened together | Preserve the exact label, control, and panel binding as one structural relationship and retain panel content once | HTML profile | Authored labels can be misspelled or repeated |
| `unsupported-tag:label`, screenshot themes | 132 | `Dark` and `Light` screenshots in UI and Task Loops pages | Generic label hits can crowd out the substantive screenshot description | Preserve the theme label and image association for display and citation. Keep screenshot alt text and avoid a standalone searchable theme passage | HTML profile | Pixels and visual-only details remain outside text retrieval |
| `unsupported-tag:object` | 26 | Graphviz asset timelines, Mermaid ERD and security diagrams, task-state illustrations | Graph source or fallback prose is already indexed, but the result lacks typed diagram context and may fragment or overemphasize diagram syntax | Recognize the supported SVG fallback pattern, retain the observed asset and fallback once, and keep unsupported fallback-free objects visible in coverage | HTML profile | Remote SVG rendering and SVG-only content were not inspected |
| `deferred-openapi-viewer` | 14 | Empty ReDoc tags and named API mount containers | Shells have zero standalone chunks by design. Excluding one without a valid pinned association could hide API content | Record a generation-scoped exclusion only after exact association, complete operation coverage, and empty-shell checks | Reassemble generation evidence. No intrinsic extraction change required | Exclusion is valid only for the verified snapshot |
| `unsupported-reference-siblings` | 8 | Four `nullable: true` occurrences and four sites with `type` plus `description` | Four sibling values appear unqualified in indexed DAGDetail summaries | Record authored siblings as ignored evidence and suppress their contract projection under OpenAPI 3.0 | OpenAPI profile | The report makes no claim about historical renderer or server behavior |

| Release | Instruction tabs | Theme tabs | Embedded objects | Viewers | 3.0 reference siblings | Total |
| --- | --- | --- | --- | --- | --- | --- |
| 2.10.5 | 44 | 0 | 1 | 1 | 4 | 50 |
| 2.11.0 | 44 | 0 | 1 | 1 | 4 | 50 |
| 3.0.6 | 0 | 0 | 1 | 2 | 0 | 3 |
| 3.1.7 | 0 | 0 | 1 | 2 | 0 | 3 |
| 3.2.1 | 0 | 0 | 1 | 2 | 0 | 3 |
| 3.3.1 | 0 | 0 | 1 | 2 | 0 | 3 |
| 3.4.0 | 2 | 66 | 8 | 2 | 0 | 78 |
| 3.4.1 | 5 | 66 | 12 | 2 | 0 | 85 |

### Tab controls and panels

Every occurrence was a Sphinx Design `label.sd-tab-label` within
`.sd-tab-set`. The label had a `for` value naming one document-unique
radio input. That input immediately preceded its label in the same
container. One `div.sd-tab-content` immediately followed the label.
All 227 bindings passed those checks. Document order and DOM locators
are stable evidence. Generated `sd-tab-item-N` identifiers have no
cross-document or cross-release meaning.

All 95 instructional panels contained text or code. All 132 theme panels
contained images with nonempty alternative text and preserved source
references. For 211 panels, indexed text was found in a block at or under
the panel locator. The remaining 16 were inside a larger compound block.
Eight Bash panels across revisions 1519 and 1273 were owned by their
surrounding caution block, and their code matched the stored projection.
Eight UI panels across revisions 244 and 1820 were owned by an
“All Dag Dependencies” or “External Conditions Only” list block, and
the exact image references matched the stored display payload. All 227
label strings also appeared in a matching local block projection at
the label or an ancestor locator. The gap is explicit attribution,
rather than missing alternative bodies. For example, the source spells
one Bash label `@tash.bash` in each of the two historical releases.
Preserve that spelling and the source locator without creating a
corrected technical identifier.

The minimal remediation is a typed tab-set relationship carrying the
observed control ID, exact label text and locator, and panel locator in
source order. Retain the existing owner for nested admonitions and lists.
Give instructional projections the relevant label before their own panel
content and retain label-to-block associations across chunk boundaries.
Keep theme selectors as display metadata when they bind image-only
panels with alt text. Preserve each image and its alt text. Treat broken,
duplicate, or ambiguous bindings as coverage findings and retain their
authored children. Test nested tabs and compound blocks before including
the pattern in the extraction profile.

| Release | HTML revision | Page | Labels | Observed labels |
| --- | --- | --- | --- | --- |
| 2.10.5 | 1519 | howto/operator/bash | 20 | `@task.bash` ×9, `BashOperator` ×10, `@tash.bash` ×1 |
| 2.10.5 | 1524 | howto/operator/python | 22 | `@task` ×3, `PythonOperator` ×3, `@task.virtualenv` ×1, `PythonVirtualenvOperator` ×1, `@task.external_python` ×1, `ExternalPythonOperator` ×1, `@task.branch` ×1, `PythonBranchOperator` ×1, `@task.branch_virtualenv` ×1, `BranchPythonVirtualenvOperator` ×1, `@task.branch_external_python` ×1, `BranchExternalPythonOperator` ×1, `@task.short_circuit` ×2, `ShortCircuitOperator` ×2, `@task.sensor` ×1, `PythonSensor` ×1 |
| 2.10.5 | 1578 | tutorial/taskflow | 2 | `Static message` ×1, `using Context` ×1 |
| 2.11.0 | 1273 | howto/operator/bash | 20 | `@task.bash` ×9, `BashOperator` ×10, `@tash.bash` ×1 |
| 2.11.0 | 1278 | howto/operator/python | 22 | `@task` ×3, `PythonOperator` ×3, `@task.virtualenv` ×1, `PythonVirtualenvOperator` ×1, `@task.external_python` ×1, `ExternalPythonOperator` ×1, `@task.branch` ×1, `PythonBranchOperator` ×1, `@task.branch_virtualenv` ×1, `BranchPythonVirtualenvOperator` ×1, `@task.branch_external_python` ×1, `BranchExternalPythonOperator` ×1, `@task.short_circuit` ×2, `ShortCircuitOperator` ×2, `@task.sensor` ×1, `PythonSensor` ×1 |
| 2.11.0 | 1332 | tutorial/taskflow | 2 | `Static message` ×1, `using Context` ×1 |
| 3.4.0 | 126 | authoring-and-scheduling/loops | 14 | `Dark` ×7, `Light` ×7 |
| 3.4.0 | 235 | start | 2 | `uv` ×1, `pip` ×1 |
| 3.4.0 | 244 | ui | 52 | `Dark` ×26, `Light` ×26 |
| 3.4.1 | 1699 | authoring-and-scheduling/language-sdks/index | 3 | `TypeScript` ×1, `Java` ×1, `Go` ×1 |
| 3.4.1 | 1702 | authoring-and-scheduling/loops | 14 | `Dark` ×7, `Light` ×7 |
| 3.4.1 | 1811 | start | 2 | `uv` ×1, `pip` ×1 |
| 3.4.1 | 1820 | ui | 52 | `Dark` ×26, `Light` ×26 |

### Embedded SVG objects

All 26 objects specify `type="image/svg+xml"`. Eight occurrences use
Graphviz and eighteen use Mermaid. None were identifiable as a purely
decorative asset from the stored evidence. Each has fallback source or
prose that conveys instructional content, and that fallback appears in
the stored local text in the owning section. Its corresponding block's
display payload also retains the exact `data` value in all 26 cases.
Ten 3.4.1 objects sit inside links pointing to the same asset. Their
fallback and asset evidence can be owned by a compound block whose
locator starts at preceding text.

The dataset and asset timelines have Graphviz event nodes and edges
under their multiple-input scheduling sections. The two ERD revisions
carry Mermaid entity and relationship declarations, about 14,531
normalized characters each. JWT and workload isolation include
flowcharts and a sequence diagram. The four Task Instance images
have prose fallbacks describing the main, deferred, waiting, and clearing
paths. The fallback content was examined in stored HTML. Associated SVG
bytes and visual-only annotations were outside this inspection.

Add a narrow typed embedded-diagram representation for an observed SVG
with nonempty authored fallback. Retain the asset path and optional
authored link as source evidence, record the fallback kind, and render
and index the fallback once. Keep prose distinct from DOT or Mermaid
source and apply the existing code-aware length rules where the fallback
has usable authored line boundaries. Avoid treating a blank fallback
or an arbitrary object as covered. When the evidence is insufficient,
retain a substantive diagnostic for explicit review. No asset fetch or
schema reinterpretation is needed for the observed 26.

| Release | HTML revision | Finding ID | Locator | Asset `data` value | Fallback characters | Owning section |
| --- | --- | --- | --- | --- | --- | --- |
| 2.10.5 | 1472 | 5035 | `/section[0]/section[5]/div[1]/object[0]` | `../_images/graphviz-5817c4b4cb6cd3ea7d604aa85ab3420b64a24446.svg` | 1009 | Multiple Datasets |
| 2.11.0 | 1226 | 34617 | `/section[0]/section[5]/div[1]/object[0]` | `../_images/graphviz-5817c4b4cb6cd3ea7d604aa85ab3420b64a24446.svg` | 1009 | Multiple Datasets |
| 3.0.6 | 982 | 61911 | `/section[0]/section[2]/div[1]/object[0]` | `../_images/graphviz-769230a69f85fd7f73ee8be3c4fe44f8629431c9.svg` | 995 | Multiple assets |
| 3.1.7 | 778 | 76901 | `/section[0]/section[2]/div[1]/object[0]` | `../_images/graphviz-769230a69f85fd7f73ee8be3c4fe44f8629431c9.svg` | 995 | Multiple assets |
| 3.2.1 | 571 | 93840 | `/section[0]/section[2]/div[1]/object[0]` | `../_images/graphviz-769230a69f85fd7f73ee8be3c4fe44f8629431c9.svg` | 995 | Multiple assets |
| 3.3.1 | 351 | 113051 | `/section[0]/section[2]/div[1]/object[0]` | `../_images/graphviz-769230a69f85fd7f73ee8be3c4fe44f8629431c9.svg` | 995 | Multiple assets |
| 3.4.0 | 113 | 135274 | `/section[0]/section[2]/div[1]/object[0]` | `../_images/graphviz-ccbe990c12045f8693334ae36e985444dcd00d21.svg` | 995 | Multiple assets |
| 3.4.0 | 161 | 140777 | `/section[0]/object[0]` | `_images/mermaid-0ddb16e1ac2904abee24e017cf2089c11f6ad0a7.svg` | 14531 | ERD Schema of the Database |
| 3.4.0 | 221 | 154081 | `/section[0]/section[0]/object[0]` | `../_images/mermaid-892cff98c6a7ed3c04fb93edbdc70b2325d15b90.svg` | 578 | Overview |
| 3.4.0 | 221 | 154086 | `/section[0]/section[1]/object[0]` | `../_images/mermaid-35e4a6c427397c0b7571290164a81fd3cb27391b.svg` | 645 | Signing and Cryptography |
| 3.4.0 | 221 | 154121 | `/section[0]/section[3]/section[3]/object[0]` | `../_images/mermaid-c85b136c7f52fd1776f2402d987141e3c1852b33.svg` | 946 | Token delivery to workers |
| 3.4.0 | 221 | 154129 | `/section[0]/section[3]/section[4]/object[0]` | `../_images/mermaid-8e318e40fcca66c742b5b2c5c8ca159dc9e81539.svg` | 897 | Token validation (Execution API) |
| 3.4.0 | 230 | 154411 | `/section[0]/section[6]/object[0]` | `../_images/mermaid-b66e9df8b41abe1f5b707de59398ab8e0e3d6d94.svg` | 913 | JWT authentication and workload isolation |
| 3.4.0 | 230 | 154422 | `/section[0]/section[6]/section[2]/dl[0]/dd[2]/object[0]` | `../_images/mermaid-e9783b85b627548fc6048cbd071df1d020129f4c.svg` | 896 | Deployment hardening for improved isolation |
| 3.4.1 | 1689 | 160441 | `/section[0]/section[2]/div[1]/object[0]` | `../_images/graphviz-ccbe990c12045f8693334ae36e985444dcd00d21.svg` | 995 | Multiple assets |
| 3.4.1 | 1734 | 165831 | `/section[0]/section[1]/section[0]/a[0]/object[0]` | `../_images/mermaid-4d8a2e4b44711ed38e46a119e53270e12ec1ca72.svg` | 486 | How a Task Instance moves between states |
| 3.4.1 | 1734 | 165835 | `/section[0]/section[1]/section[0]/a[1]/object[0]` | `../_images/mermaid-0662b4b931861bc736d90ec49c336189c29f847e.svg` | 274 | How a Task Instance moves between states |
| 3.4.1 | 1734 | 165838 | `/section[0]/section[1]/section[0]/a[2]/object[0]` | `../_images/mermaid-2c89eeb36949d9245b9a9c0cd14c8737a2c78063.svg` | 289 | How a Task Instance moves between states |
| 3.4.1 | 1734 | 165841 | `/section[0]/section[1]/section[0]/a[3]/object[0]` | `../_images/mermaid-13c7a29f9abb6256f1f644f700dc91cc4b1bb48c.svg` | 169 | How a Task Instance moves between states |
| 3.4.1 | 1737 | 165992 | `/section[0]/a[0]/object[0]` | `_images/mermaid-8abc4c5149cbe76cc0451c586e07b782a650a8ed.svg` | 14531 | ERD Schema of the Database |
| 3.4.1 | 1797 | 179634 | `/section[0]/section[0]/a[0]/object[0]` | `../_images/mermaid-892cff98c6a7ed3c04fb93edbdc70b2325d15b90.svg` | 578 | Overview |
| 3.4.1 | 1797 | 179639 | `/section[0]/section[1]/a[0]/object[0]` | `../_images/mermaid-35e4a6c427397c0b7571290164a81fd3cb27391b.svg` | 645 | Signing and Cryptography |
| 3.4.1 | 1797 | 179674 | `/section[0]/section[3]/section[3]/a[0]/object[0]` | `../_images/mermaid-c85b136c7f52fd1776f2402d987141e3c1852b33.svg` | 946 | Token delivery to workers |
| 3.4.1 | 1797 | 179682 | `/section[0]/section[3]/section[4]/a[0]/object[0]` | `../_images/mermaid-8e318e40fcca66c742b5b2c5c8ca159dc9e81539.svg` | 897 | Token validation (Execution API) |
| 3.4.1 | 1806 | 179968 | `/section[0]/section[6]/a[0]/object[0]` | `../_images/mermaid-b66e9df8b41abe1f5b707de59398ab8e0e3d6d94.svg` | 913 | JWT authentication and workload isolation |
| 3.4.1 | 1806 | 179979 | `/section[0]/section[6]/section[2]/dl[0]/dd[2]/a[0]/object[0]` | `../_images/mermaid-e9783b85b627548fc6048cbd071df1d020129f4c.svg` | 896 | Deployment hardening for improved isolation |

### Snapshot-scoped API viewer shells

Eight shells in releases 2.10.5 through 3.2.1 were empty
`<redoc>` elements at `/redoc[0]`. The six later shells were empty
`div.docutils.container` mounts named `core-rest-api-ref` or
`sam-token-api-ref`. The eight older viewer pages had no retrieval
units. The six later pages retained their authored page title in a
context-only unit and had pager exclusions. Inspection of the selected
HTML body found no substantive viewer text requiring a passage.

Each shell had exactly one same-acquisition resource observation through
its acquisition item. For each linked YAML revision, an independent
YAML parse enumerated the exact recognized method and literal path
pairs. The stored OpenAPI operation unit set matched with zero missing,
unexpected, or duplicate pairs. Together the 14 associations account
for all 915 operations. The legacy page observations have null observed
HTML URLs. Preserve that historical limitation and the observed
resource URLs. Acquisition 34 has observed HTML page URLs for both
associations.

Use an accounted-for exclusion at generation scope. Require an empty
recognized shell, its exact pinned acquisition item association, and
the linked revision's complete operation extraction. Preserve the HTML
locator, any surrounding title or prose, the observation, and the
validation evidence. A later acquisition must re-establish the association.
A shell with authored body text or missing, ambiguous, or incomplete
OpenAPI evidence remains a review candidate. The existing build flag
only confirms searchable operations exist. That flag alone does not
establish completeness or authorize an exclusion.

| Release | Acquisition | HTML revision | Finding ID | Locator | YAML revision | Exact YAML resource URL | Authored / extracted operations |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 2.10.5 | 23 | 1570 | 28089 | `/redoc[0]` | 16 | `https://airflow.apache.org/docs/apache-airflow/2.10.5/_specs/v1.yaml` | 89 / 89 |
| 2.11.0 | 22 | 1324 | 57768 | `/redoc[0]` | 15 | `https://airflow.apache.org/docs/apache-airflow/2.11.0/_specs/v1.yaml` | 89 / 89 |
| 3.0.6 | 21 | 998 | 64472 | `/redoc[0]` | 13 | `https://airflow.apache.org/docs/apache-airflow/3.0.6/_specs/v2-simple-auth-manager-generated.yaml` | 4 / 4 |
| 3.0.6 | 21 | 1078 | 72809 | `/redoc[0]` | 14 | `https://airflow.apache.org/docs/apache-airflow/3.0.6/_specs/v2-rest-api-generated.yaml` | 99 / 99 |
| 3.1.7 | 20 | 794 | 79494 | `/redoc[0]` | 11 | `https://airflow.apache.org/docs/apache-airflow/3.1.7/_specs/v2-simple-auth-manager-generated.yaml` | 4 / 4 |
| 3.1.7 | 20 | 880 | 89496 | `/redoc[0]` | 12 | `https://airflow.apache.org/docs/apache-airflow/3.1.7/_specs/v2-rest-api-generated.yaml` | 108 / 108 |
| 3.2.1 | 19 | 587 | 96653 | `/redoc[0]` | 9 | `https://airflow.apache.org/docs/apache-airflow/3.2.1/_specs/v2-simple-auth-manager-generated.yaml` | 4 / 4 |
| 3.2.1 | 19 | 676 | 108054 | `/redoc[0]` | 10 | `https://airflow.apache.org/docs/apache-airflow/3.2.1/_specs/v2-rest-api-generated.yaml` | 110 / 110 |
| 3.3.1 | 18 | 372 | 116470 | `/section[0]/div[0]` | 7 | `https://airflow.apache.org/docs/apache-airflow/3.3.1/_static/dot-dot/src/airflow/api_fastapi/auth/managers/simple/openapi/v2-simple-auth-manager-generated.yaml` | 4 / 4 |
| 3.3.1 | 18 | 467 | 129771 | `/section[0]/div[0]` | 8 | `https://airflow.apache.org/docs/apache-airflow/3.3.1/_static/dot-dot/src/airflow/api_fastapi/core_api/openapi/v2-rest-api-generated.yaml` | 128 / 128 |
| 3.4.0 | 33 | 138 | 139409 | `/section[0]/div[0]` | 5 | `https://airflow.apache.org/docs/apache-airflow/3.4.0/_static/dot-dot/src/airflow/api_fastapi/auth/managers/simple/openapi/v2-simple-auth-manager-generated.yaml` | 4 / 4 |
| 3.4.0 | 33 | 234 | 154583 | `/section[0]/div[0]` | 6 | `https://airflow.apache.org/docs/apache-airflow/3.4.0/_static/dot-dot/src/airflow/api_fastapi/core_api/openapi/v2-rest-api-generated.yaml` | 134 / 134 |
| 3.4.1 | 34 | 1714 | 164609 | `/section[0]/div[0]` | 17 | `https://airflow.apache.org/docs/apache-airflow/3.4.1/_static/dot-dot/src/airflow/api_fastapi/auth/managers/simple/openapi/v2-simple-auth-manager-generated.yaml` | 4 / 4 |
| 3.4.1 | 34 | 1810 | 180140 | `/section[0]/div[0]` | 18 | `https://airflow.apache.org/docs/apache-airflow/3.4.1/_static/dot-dot/src/airflow/api_fastapi/core_api/openapi/v2-rest-api-generated.yaml` | 134 / 134 |

### Historical OpenAPI 3.0 reference siblings

Both historic specifications declare OpenAPI 3.0.3. At these schema
sites, a Reference Object substitutes for a Schema Object. The 3.0.3
Reference Object requires additional properties to be ignored, and the
Schema Object's own `nullable` applies to an explicit `type` in the
same Schema Object. Preserve authored evidence without promoting these
siblings to effective schema fields. [OpenAPI 3.0.3 Reference Object and Schema Object](https://spec.openapis.org/oas/v3.0.3#reference-object)

For each release, the `timezone` occurrence points to `Timezone`,
whose target declares `type: string`. The `dag_run_timeout` occurrence
points to `TimeDelta`, whose target independently declares an object
with its own `nullable: true`. That target field is distinct from
the ignored occurrence sibling. Both occurrence objects appear verbatim
in the expanded `DAGDetail` summary for
`GET /dags/{dag_id}/details`. Operation metadata preserves the pointer,
definition, unsupported sibling name, and hop-limit state. The
summary text lacks that distinction and can make occurrence-level
nullability look effective.

The `action` and `resource` occurrences point to the `Action` and
`Resource` component schemas. Both targets have their own object type
and descriptions. No operation metadata referenced either occurrence
in the stored generation. Exact canonical matching also found neither
authored sibling object in an operation block. For all eight rows, the
coverage payload retains the sibling names while the pinned YAML
retains the values. The old audit's eight findings include four
`nullable` occurrences and four `type` plus `description` occurrences.

For 3.0, preserve the exact sibling names and values in structured
authored-only evidence at each reference occurrence. Apply the same
filter recursively when serializing compositions and properties into
operation summaries. Keep the reference pointer and the resolved
target's independent fields. Mark the siblings as ignored under the
declared dialect and keep the diagnostic evidence reproducible. Test
both target types above, both unused permission fields, adjacent
schema fields, and 3.1 behavior. The isolated inventory did not assess
historical renderer or API runtime behavior.

The stored diagnostic key for every row below is
`unsupported-reference-siblings`. All eight share the OpenAPI extraction
fingerprint `e78f153457e5aa0612b5078a822ff96fe73b0f54847fe23d8e164c1f15abfed0`.
The two resource URLs are the public `_specs/v1.yaml` URLs for their
respective releases.

| Release | YAML revision | Finding ID | Occurrence locator | Authored reference and siblings | Evidence digest |
| --- | --- | --- | --- | --- | --- |
| 2.10.5 | 16 | 29527 | `#/components/schemas/DAGDetail/allOf/1/properties/timezone/%24ref` | `{"$ref":"#/components/schemas/Timezone","nullable":true}` | `7c21da55612328a4b16526dda448c13fba97b9c4d2329967184beab53cece057` |
| 2.10.5 | 16 | 29529 | `#/components/schemas/DAGDetail/allOf/1/properties/dag_run_timeout/%24ref` | `{"$ref":"#/components/schemas/TimeDelta","nullable":true}` | `630ecb75f634a5e5ae72d72c01e61f6dceb6affdf8b26153efe8070cd5a6e1c9` |
| 2.10.5 | 16 | 29550 | `#/components/schemas/ActionResource/properties/action/%24ref` | `{"type":"object","$ref":"#/components/schemas/Action","description":"The permission action"}` | `c46f67a0ea2e95ff308c1b98dafe5f8bcb4cad6aad8cab4cd7e8af48bc6d9a68` |
| 2.10.5 | 16 | 29552 | `#/components/schemas/ActionResource/properties/resource/%24ref` | `{"type":"object","$ref":"#/components/schemas/Resource","description":"The permission resource"}` | `0806dfef8dd282a9ef3ef01a3dde203e0ecd8f19a3cf1418c68319763c0e64be` |
| 2.11.0 | 15 | 59206 | `#/components/schemas/DAGDetail/allOf/1/properties/timezone/%24ref` | `{"$ref":"#/components/schemas/Timezone","nullable":true}` | `7c21da55612328a4b16526dda448c13fba97b9c4d2329967184beab53cece057` |
| 2.11.0 | 15 | 59208 | `#/components/schemas/DAGDetail/allOf/1/properties/dag_run_timeout/%24ref` | `{"$ref":"#/components/schemas/TimeDelta","nullable":true}` | `630ecb75f634a5e5ae72d72c01e61f6dceb6affdf8b26153efe8070cd5a6e1c9` |
| 2.11.0 | 15 | 59229 | `#/components/schemas/ActionResource/properties/action/%24ref` | `{"type":"object","$ref":"#/components/schemas/Action","description":"The permission action"}` | `c46f67a0ea2e95ff308c1b98dafe5f8bcb4cad6aad8cab4cd7e8af48bc6d9a68` |
| 2.11.0 | 15 | 59231 | `#/components/schemas/ActionResource/properties/resource/%24ref` | `{"type":"object","$ref":"#/components/schemas/Resource","description":"The permission resource"}` | `0806dfef8dd282a9ef3ef01a3dde203e0ecd8f19a3cf1418c68319763c0e64be` |

### Exceptions, fingerprints, and history

No coverage exception is proposed. The tab and diagram gaps have
specific extraction fixes. Viewer disposition can be derived from
pinned membership. The 3.0 sibling findings require an authored versus
effective distinction in indexed evidence. Should a later review
propose an exception, bind it to the exact revision, fingerprint,
locator, diagnostic ID and key, evidence digest, recovered content,
reviewer and rationale, with a stated remaining limitation. An
exception for one revision or algorithm version does not transfer.

With the current profile granularity, changing HTML-specific extraction
files invalidates HTML bundle reuse for all **1,813** pinned revisions
across the eight releases. Changing OpenAPI-specific files invalidates
reuse for all **14** YAML revisions, including the twelve without
reference-sibling findings. Keep shared chunking, identity, and
manifest-input files stable where practical. Changes to shared
fingerprint inputs would invalidate both kinds. Regeneration should
build successor generations against the pinned acquisitions and leave
all original profile records, attempts, diagnostic rows, bundles,
and generation manifests available for replay.

Viewer disposition belongs to a versioned generation policy, separate
from immutable revision extraction. Applying it would require a
successor assembly policy and build identity that cannot take the
current assembled-generation fast path for the original policy.
Preserving extraction reuse for a viewer-only change requires keeping
the changed implementation outside the files hashed by the extraction
profiles, or explicitly revising the profile contract for owner review.
When combined with the proposed HTML changes, the viewer checks can run
during the same successor builds.

### Airflow PostgreSQL adapter

The runtime fix overrides only the connection construction in the
manual retrieval DAG. The Airflow hook still supplies the configured
connection arguments. The override returns the psycopg2 connection
required by storage session controls and JSON adaptation. Release,
acquisition, content and source URL selection, extraction dispatch,
parser options, source locators, and caller-supplied Git provenance
pass through the same generation code. The DAG file is outside both
extraction implementation manifests. The preflight fingerprints match
both persisted profile rows, and the completed attempts retain the
supplied Git commit and dirty flag. The original driver mismatch failed
before pinning and left no extraction rows to reinterpret.

### Reproduction

Use the pinned membership view in the audit query above. Join
`retrieval_coverage` and the extraction profile and select
`substantive AND outcome IN ('unsupported','failed')`. Keep
`c.id`, `c.locator`, `c.diagnostic_key`, `c.evidence_digest`,
`c.detail`, and `c.recovered_content` through each join. The following
query produces one evidence row per finding.

```sql
SELECT b.version, b.acquisition_id, b.source_kind, b.revision_id, b.source,
       p.fingerprint, c.id, c.locator, c.diagnostic_key, c.evidence_digest,
       c.detail, c.recovered_content
FROM audit_base b
JOIN retrieval_extraction e ON e.id = b.extraction_id
JOIN retrieval_extraction_profile p ON p.id = e.profile_id
JOIN retrieval_coverage c ON c.extraction_id = e.id
WHERE c.substantive AND c.outcome IN ('unsupported','failed')
ORDER BY b.version, b.source_kind, b.revision_id, c.locator, c.id;
```

Load `documentation_revisions.content_html` by the pinned HTML revision
and locate each tag using `HtmlDocument` with the configured parser.
Check radio IDs in the full selected DOM before testing sibling order.
Compare block text and display payload at or below each panel locator,
then inspect the containing compound block for the 16 exceptions to
direct ownership. For objects, compare the normalized fallback with
`retrieval_block.local_text` and the literal asset path with the display
payload. Check that each nearby section retains independent prose where
authored. For viewers, join acquisition items to observations on both
acquisition ID and document path, then compare the recognized YAML path
and method set with `retrieval_unit.metadata` for the associated revision.
For reference siblings, percent-decode the fragment, decode each JSON
Pointer segment, inspect the parent mapping and target, and compare the
canonical authored node against stored operation text and metadata.

## Coverage remediation implementation — 5.5.5.7.9.2

The owner approved the four dispositions. Successor builds use the same
pinned acquisitions as the initial audit and preserve the original
generations, bundles, and diagnostics.

### Implementation and validation boundary

- Instructional tabs use separate structural narrative units underneath
  their existing logical owner. Each unit's exact authored label is a
  nonlocal block inherited by each of its passages. The block and unit
  carry the observed control and panel locators. Nested tab groups
  delegate their panels once, with the surrounding list or admonition
  retaining its own content. Validated image-only Dark/Light labels
  remain in display metadata. Their image alternative text remains
  searchable. Ambiguous radio and label relationships remain unsupported.
- SVG objects with authored fallback retain their original asset
  attribute and fallback display subtree, with a typed diagram marker.
  Standalone Graphviz and Mermaid fallback with recognizable authored
  syntax uses the existing line-aware code projection. Compound owners
  retain their authored block structure. Each recognized object records
  `diagram-visual-content-not-indexed`, an explicit exclusion for the
  visual-only content. Unsupported objects without fallback still block
  coverage.
- The `snapshot-viewer-coverage-v2` assembly policy requires one recognized
  empty HTML shell with one exact snapshot association and a complete
  OpenAPI operation inventory. Direct YAML method/path candidates must
  exactly match both extracted operation diagnostics and searchable units
  with chunks. Failed or substantive unsupported OpenAPI coverage and
  other unresolved substantive HTML block the exclusion. An unresolved
  path-item reference is insufficient evidence for this policy. The
  recorded exclusion includes the original diagnostic ID, locator, and
  digest. Its scope is the generation manifest, and original HTML
  coverage stays immutable. The policy version participates in assembled
  generation lookup and the manifest digest.
- OpenAPI 3.0 recognized Reference Objects supply effective reference
  values without their ignored siblings. A recursive projection removes
  those siblings at inventoried reference positions, including inside
  schema composition. Coverage retains the original typed sibling
  values and evidence pointers as `ignored-reference-siblings`.
  Valid nearby Schema Object fields remain in the projection. OpenAPI
  3.1 processing retains the previously approved separate schema and
  reference semantics.
- Storage still uses psycopg2 through the dedicated Airflow hook. The
  isolated test exercised an actual PostgreSQL connection and confirmed
  the adapter supported session controls. The DAG names, exact source
  reads, and Git provenance inputs retain their previous contract.

Coverage accounting is evaluated in the assembly manifest. The existing
PostgreSQL validation trigger still consults raw revision findings. Final
validation must reconcile the generation-scoped viewer evidence with
that gate in the next checkpoint. This checkpoint leaves all generations
in building state.

### Preflight and test execution

Before the successor builds, the PostgreSQL filesystem had about 949 GiB
available. The Windows host drive had 840,980,987,904 bytes available.
The database measured 868,334,615 bytes and the retrieval relations
measured 416,980,992 bytes. The baseline had eight original building
generations, 1,827 completed bundles and attempts, 275 substantive
blockers, zero publications, and zero approved exceptions. Original
fingerprints, manifests, and finding counts are recorded above.

Run the complete test directory from `airflow` in the existing runtime
with `RETRIEVAL_TEST_DSN` pointing to a fresh isolated PostgreSQL 16
database. The runtime image provided the existing dependencies.

```sh
python -B -m pytest -p no:cacheprovider -q tests
```

The run passed **296 tests** and failed one unchanged example policy test
for `repository_intelligence_documentation`. That test expects at least
two DAG-level retries, but the acquisition DAG declares its retry
behavior on the task and supplies no DAG default. The new remediation
and adapter tests passed. The live runtime reported zero DAG import
errors.

### Successor execution and comparison

The eight sequential live DAG runs succeeded on the existing acquisitions.
Each extracted its complete membership with zero reuse under the revised
profiles. The summed task time was **313.13 seconds**, compared with
313.47 seconds for the original builds. The timings below distinguish
extractor work, bundle persistence, total task duration, and scheduler
queue-to-finish time. PostgreSQL stored 1,827 new completed attempts and
bundles, bringing the retained total to 3,654 of each. The historical
profiles and manifests still match the preflight records. Canonical
manifest digests and stored membership arrays were independently checked
for all sixteen generations. Successful successor attempts record Git
commit `834eebdc635f1bfb2521546b444702215a705ba6` and dirty implementation
state. The scheduler restored the manual DAG's paused state.

| Release | Acquisition | Original gen. | Successor gen. | Members | Extract s | Persist s | Task original / successor s | Queue to finish s | Successor manifest digest |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 2.10.5 | 23 | 1 | 9 | 247 | 5.95 | 33.28 | 46.36 / 46.00 | 47.35 | `a64b7a238d76415566d6ffd4fc1c2bc3b2063e28cd70167899a44ce4552447d5` |
| 2.11.0 | 22 | 2 | 10 | 247 | 5.83 | 33.47 | 46.34 / 45.61 | 47.42 | `38f3682d91efd2ee149003f4a2d8372109937c5cd3af025a37feee597009342d` |
| 3.0.6 | 21 | 3 | 11 | 199 | 3.96 | 19.89 | 29.08 / 28.99 | 29.32 | `472121ae7432f9ac849f5cb88e0557ba75f3310b51f52319186a561daf093fb2` |
| 3.1.7 | 20 | 4 | 12 | 206 | 4.41 | 21.17 | 30.72 / 30.71 | 32.08 | `231b41db4ecf551bedbe45202a61cc3a999c26247ca81953a90933fc635f23a4` |
| 3.2.1 | 19 | 5 | 13 | 211 | 4.86 | 23.45 | 32.95 / 33.81 | 34.20 | `358dfd68b255769b6c9af4e49faa775d921496c2acf7e5b2114827c63ce651aa` |
| 3.3.1 | 18 | 6 | 14 | 233 | 5.80 | 27.90 | 39.25 / 39.65 | 40.88 | `bbb13e2bd09b6c191023a58bd023723cda425887cd5fb2fcc59c2467488c3e2f` |
| 3.4.0 | 33 | 7 | 15 | 242 | 6.67 | 31.71 | 44.46 / 44.33 | 46.33 | `2aa7cfa132aa47664a260f9d94a55fa6979ace70c882ee7ab8b404b7efa269ea` |
| 3.4.1 | 34 | 8 | 16 | 242 | 6.73 | 31.16 | 44.31 / 44.02 | 45.26 | `9ca008c1d0a49d9a9f45c468e4456db5ee131d29eec300430d49c73dab165443` |

| id | kind | algorithm_version | fingerprint | implementation_digest |
| --- | --- | --- | --- | --- |
| 1 | html | release-notes-html-v4 | f3de590bec71fafabd7baa0f0c781fd7b2785aedee196999eb2c276ed761676d | fa06539b5c9e74713daafecc205656d7d1daf47eebd31a42b6457bb8dffb99f8 |
| 2 | openapi | openapi-v1 | e78f153457e5aa0612b5078a822ff96fe73b0f54847fe23d8e164c1f15abfed0 | f5a32208c91e2b5af40e36529614adea60a43c2ec68f6c4084009844429c11f2 |
| 19 | html | structure-aware-html-v5 | 502c5573adf21079435a94fe75b7eaad61f2eedc4f01069147880d907aa02102 | e4fe9b6450018a9ad8f043eeec6e7724b6d050bbdc3465cca24aa61f96fa7add |
| 20 | openapi | openapi-v2 | 844f4456efea3f17e272d9be233284abbd011945fc356592f1e0371f9809c779 | e442312309bfac9c1bf737112a8534a7767af4c3d7329f7ee67de7076fbd4250 |

All 1,813 HTML and 14 OpenAPI revision IDs matched in both directions.
All 915 OpenAPI method/path identities also matched. The output grew
from **65,958 to 66,053 units** and from **62,082 to 62,178 chunks**.
The 95 added units are instructional alternatives. Tab-affected
documents gained 93 chunks net. The 3.4.0 database ERD gained three
chunks after the diagram fallback received line-aware subdivision.
The 3.4.1 ERD remained a compound block. Release-note, configuration,
Python, and OpenAPI unit and chunk counts stayed constant. Identifier
and literal occurrence multisets matched exactly by revision, source
locator, and values, including identifier attribution and group context.

Cells in the next table show original / successor.

| version | kind | revisions | units | chunks | identifiers | literals |
| --- | --- | --- | --- | --- | --- | --- |
| 2.10.5 | html | 246 / 246 | 11686 / 11730 | 11046 / 11090 | 17976 / 17976 | 11105 / 11105 |
| 2.10.5 | openapi | 1 / 1 | 89 / 89 | 89 / 89 | 3789 / 3789 | 137 / 137 |
| 2.11.0 | html | 246 / 246 | 11726 / 11770 | 11080 / 11124 | 18099 / 18099 | 11197 / 11197 |
| 2.11.0 | openapi | 1 / 1 | 89 / 89 | 89 / 89 | 3789 / 3789 | 137 / 137 |
| 3.0.6 | html | 197 / 197 | 4983 / 4983 | 4609 / 4609 | 10338 / 10338 | 7441 / 7441 |
| 3.0.6 | openapi | 2 / 2 | 103 / 103 | 103 / 103 | 3831 / 3831 | 189 / 189 |
| 3.1.7 | html | 204 / 204 | 5700 / 5700 | 5287 / 5287 | 12077 / 12077 | 8483 / 8483 |
| 3.1.7 | openapi | 2 / 2 | 112 / 112 | 118 / 118 | 4359 / 4359 | 205 / 205 |
| 3.2.1 | html | 209 / 209 | 6316 / 6316 | 5878 / 5878 | 14150 / 14150 | 10090 / 10090 |
| 3.2.1 | openapi | 2 / 2 | 114 / 114 | 125 / 125 | 4479 / 4479 | 208 / 208 |
| 3.3.1 | html | 231 / 231 | 7463 / 7463 | 6991 / 6991 | 18427 / 18427 | 13454 / 13454 |
| 3.3.1 | openapi | 2 / 2 | 132 / 132 | 150 / 150 | 5260 / 5260 | 269 / 269 |
| 3.4.0 | html | 240 / 240 | 8497 / 8499 | 8014 / 8019 | 22078 / 22078 | 16376 / 16376 |
| 3.4.0 | openapi | 2 / 2 | 138 / 138 | 157 / 157 | 5848 / 5848 | 292 / 292 |
| 3.4.1 | html | 240 / 240 | 8672 / 8677 | 8188 / 8191 | 22481 / 22481 | 16608 / 16608 |
| 3.4.1 | openapi | 2 / 2 | 138 / 138 | 158 / 158 | 5858 / 5858 | 305 / 305 |

| kind | stage | attribution | slices | chars |
| --- | --- | --- | --- | --- |
| html | original | inherited | 193385 | 4160768 |
| html | original | local | 105716 | 15607706 |
| html | successor | inherited | 193645 | 4164954 |
| html | successor | local | 105517 | 15610625 |
| openapi | original | expanded_reference | 2615 | 668329 |
| openapi | original | inherited | 2390 | 85423 |
| openapi | original | local | 16437 | 1533990 |
| openapi | successor | expanded_reference | 2615 | 668265 |
| openapi | successor | inherited | 2390 | 85423 |
| openapi | successor | local | 16437 | 1533990 |

HTML local slices changed when instructional panels moved to their
own units and diagram fallback was resegmented. The 95 instructional
units yielded 95 live corpus passages. All 95 have an inherited slice
from their own label's DOM locator. Oversized synthetic fixtures also
verify the label survives subdivision into multiple passages. Expanded
OpenAPI text decreased by exactly 64 characters across both public 3.0
specifications. The targeted checks found no ignored sibling in those
effective projections, and all eight authored values remain inspectable.
All OpenAPI 3.1 block search projections matched by revision and locator.

### Coverage reconciliation

All **275 original findings** matched a successor disposition at the
same revision and locator. All 26 SVG objects retained a visual
limitation marker and an asset-bearing display block. All 14 viewer
shells retain the immutable raw unsupported diagnostic. Their manifest
dispositions account for them as generation exclusions. The eight
successor manifests have zero unresolved blockers. No exception was
approved. The new diagnostic keys record 26 visual-only diagram
limitations and eight authored-but-ignored 3.0 sibling mappings.
Oversized diagnostics declined from 14 to 13, while ownership block
records increased by sixteen where compound tab groups were split.
No searchable zero-chunk unit, duplicate block owner at the same
revision locator, failed coverage record, or unexplained candidate
was found.

| Release | Original category | Original findings | Accounted |
| --- | --- | --- | --- |
| 2.10.5 | deferred-openapi-viewer | 1 | 1 |
| 2.10.5 | unsupported-reference-siblings | 4 | 4 |
| 2.10.5 | unsupported-tag:label | 44 | 44 |
| 2.10.5 | unsupported-tag:object | 1 | 1 |
| 2.11.0 | deferred-openapi-viewer | 1 | 1 |
| 2.11.0 | unsupported-reference-siblings | 4 | 4 |
| 2.11.0 | unsupported-tag:label | 44 | 44 |
| 2.11.0 | unsupported-tag:object | 1 | 1 |
| 3.0.6 | deferred-openapi-viewer | 2 | 2 |
| 3.0.6 | unsupported-tag:object | 1 | 1 |
| 3.1.7 | deferred-openapi-viewer | 2 | 2 |
| 3.1.7 | unsupported-tag:object | 1 | 1 |
| 3.2.1 | deferred-openapi-viewer | 2 | 2 |
| 3.2.1 | unsupported-tag:object | 1 | 1 |
| 3.3.1 | deferred-openapi-viewer | 2 | 2 |
| 3.3.1 | unsupported-tag:object | 1 | 1 |
| 3.4.0 | deferred-openapi-viewer | 2 | 2 |
| 3.4.0 | unsupported-tag:label | 68 | 68 |
| 3.4.0 | unsupported-tag:object | 8 | 8 |
| 3.4.1 | deferred-openapi-viewer | 2 | 2 |
| 3.4.1 | unsupported-tag:label | 71 | 71 |
| 3.4.1 | unsupported-tag:object | 12 | 12 |

| stage | outcome | records | substantive |
| --- | --- | --- | --- |
| original | excluded | 2498 | 2486 |
| original | extracted | 179555 | 138517 |
| original | unsupported | 275 | 275 |
| successor | excluded | 2532 | 2494 |
| successor | extracted | 179570 | 138532 |
| successor | unsupported | 14 | 14 |

| code | outcome | old_count | new_count |
| --- | --- | --- | --- |
| diagram-visual-content-not-indexed | excluded | 0 | 26 |
| ignored-reference-siblings | excluded | 0 | 8 |
| oversized | extracted | 14 | 13 |
| owned-block | extracted | 125713 | 125729 |
| unsupported-reference-siblings | unsupported | 8 | 0 |
| unsupported-tag | unsupported | 253 | 0 |

### Storage and pending retrieval

The retrieval relations grew from **416,980,992 to 830,857,216 bytes**
with both versions retained, an increase of 413,876,224 bytes. The
database grew from 868,334,615 to 1,282,382,871 bytes. Database-wide
totals include other objects. Each relation's total includes heap
forks, indexes, and TOAST.

| Retrieval relation | Before bytes | After bytes |
| --- | --- | --- |
| retrieval_block | 120266752 | 240443392 |
| retrieval_chunk | 29294592 | 58400768 |
| retrieval_chunk_slice | 36331520 | 72630272 |
| retrieval_coverage | 100925440 | 201719808 |
| retrieval_coverage_exception | 24576 | 24576 |
| retrieval_evaluation | 16384 | 16384 |
| retrieval_evaluation_hit | 16384 | 16384 |
| retrieval_evaluation_query | 16384 | 16384 |
| retrieval_extraction | 565248 | 1015808 |
| retrieval_extraction_attempt | 376832 | 679936 |
| retrieval_extraction_profile | 65536 | 65536 |
| retrieval_generation | 262144 | 417792 |
| retrieval_generation_member | 188416 | 327680 |
| retrieval_identifier | 43810816 | 85860352 |
| retrieval_literal | 25354240 | 50618368 |
| retrieval_publication | 8192 | 8192 |
| retrieval_schema_installation | 24576 | 24576 |
| retrieval_search_profile | 24576 | 24576 |
| retrieval_shared_body | 8192 | 8192 |
| retrieval_unit | 59400192 | 118538240 |

All sixteen generations remain `building`. Every effective release
still returns its pinned acquisition and no publication. The live
publication and approved coverage-exception tables both have zero rows.

### Reproduction

Use the same Airflow runtime and pinned release/acquisition pairs as the
initial audit. The successor run IDs used
`retrieval-remediation-2026-12-11-<release>-<acquisition>-build`.
Unpause only the retrieval build DAG for the series, submit each exact
snapshot with the Git provenance values shown above, and wait for its
terminal state before submitting the next release. Pause the DAG after
the series. Recompute the fingerprints in the scheduler container by
calling `implementation_manifests`, `html_profile`, and `openapi_profile`
from the retrieval modules. Report the scheduler task's elapsed time
and the build manifest's extractor and persistence timers separately.

The following queries pair original and successor extraction members by
release, acquisition, kind, and revision ID. Run in one read-only audit
session apart from the session-local view.

```sql
CREATE TEMP VIEW remediation_members AS
SELECT v.version,g.id generation_id,g.acquisition_id,
 CASE WHEN g.id <= 8 THEN 'original' ELSE 'successor' END stage,
 m.extraction_id,e.output_digest,
 CASE WHEN e.html_revision_id IS NOT NULL THEN 'html' ELSE 'openapi' END kind,
 COALESCE(e.html_revision_id,e.openapi_revision_id) revision_id,
 COALESCE(d.document_path,s.url) source
FROM retrieval_generation g JOIN documentation_versions v ON v.id=g.version_id
JOIN retrieval_generation_member m ON m.generation_id=g.id JOIN retrieval_extraction e ON e.id=m.extraction_id
LEFT JOIN documentation_revisions h ON h.id=e.html_revision_id
LEFT JOIN documentation_documents d ON d.id=h.document_id
LEFT JOIN documentation_openapi_revisions o ON o.id=e.openapi_revision_id
LEFT JOIN documentation_openapi_resources s ON s.id=o.resource_id
WHERE g.id BETWEEN 1 AND 8 OR (g.manifest_digest IS NOT NULL
  AND g.validation_detail->'build'->'manifest'->>'assembly_policy'='snapshot-viewer-coverage-v2');

WITH un AS (SELECT extraction_id,count(*) n FROM retrieval_unit GROUP BY 1),
ch AS (SELECT extraction_id,count(*) n FROM retrieval_chunk GROUP BY 1),
ix AS (SELECT extraction_id,count(*) n FROM retrieval_identifier GROUP BY 1),
li AS (SELECT extraction_id,count(*) n FROM retrieval_literal GROUP BY 1),
measures AS (
 SELECT m.version,m.stage,m.kind,count(*) revisions,
 sum(coalesce(un.n,0)) units,sum(coalesce(ch.n,0)) chunks,
 sum(coalesce(ix.n,0)) identifiers,sum(coalesce(li.n,0)) literals
 FROM remediation_members m LEFT JOIN un USING(extraction_id) LEFT JOIN ch USING(extraction_id)
 LEFT JOIN ix USING(extraction_id) LEFT JOIN li USING(extraction_id) GROUP BY 1,2,3
)
SELECT a.version,a.kind,
 a.revisions||' / '||b.revisions revisions,
 a.units||' / '||b.units units,a.chunks||' / '||b.chunks chunks,
 a.identifiers||' / '||b.identifiers identifiers,a.literals||' / '||b.literals literals
 FROM measures a JOIN measures b ON a.version=b.version AND a.kind=b.kind
 WHERE a.stage='original' AND b.stage='successor' ORDER BY string_to_array(a.version,'.')::int[],a.kind;
SELECT m.kind,m.stage,s.attribution,count(*) slices,sum(s.end_char-s.start_char) chars
 FROM remediation_members m JOIN retrieval_chunk_slice s USING(extraction_id)
 GROUP BY 1,2,3 ORDER BY 1,2,3;
SELECT m.stage,c.outcome,count(*) records,count(*) FILTER(WHERE substantive) substantive
 FROM remediation_members m JOIN retrieval_coverage c USING(extraction_id) GROUP BY 1,2 ORDER BY 1,2;
SELECT m.version,c.diagnostic_key,c.outcome,c.substantive,count(*) records
 FROM remediation_members m JOIN retrieval_coverage c USING(extraction_id)
 WHERE m.stage='successor' AND (c.diagnostic_key IN ('ignored-reference-siblings','diagram-visual-content-not-indexed')
   OR c.outcome='failed' OR (c.substantive AND c.outcome='unsupported'))
 GROUP BY 1,2,3,4 ORDER BY string_to_array(m.version,'.')::int[],2;
SELECT m.version,m.stage,count(*) FROM remediation_members m JOIN retrieval_block b USING(extraction_id)
 GROUP BY 1,2,m.extraction_id,b.locator HAVING count(DISTINCT b.owner_id)>1;
SELECT m.stage,count(*) FROM remediation_members m JOIN retrieval_unit u USING(extraction_id)
 WHERE u.searchable AND NOT EXISTS (SELECT FROM retrieval_chunk c WHERE c.unit_id=u.id) GROUP BY 1;

WITH listings AS (
 SELECT a.version,a.kind,a.source,a.revision_id,c.id,c.locator,c.diagnostic_key,b.extraction_id,b.generation_id
 FROM remediation_members a JOIN remediation_members b USING(version,acquisition_id,kind,revision_id)
 JOIN retrieval_coverage c ON c.extraction_id=a.extraction_id
 WHERE a.stage='original' AND b.stage='successor' AND c.substantive AND c.outcome IN ('unsupported','failed')
), dispositions AS (
 SELECT l.*,
 CASE l.diagnostic_key
 WHEN 'unsupported-tag:label' THEN
   EXISTS(SELECT FROM retrieval_unit u WHERE u.extraction_id=l.extraction_id AND u.metadata->'tab_binding'->>'label_locator'=l.locator)
   OR EXISTS(SELECT FROM retrieval_block z WHERE z.extraction_id=l.extraction_id AND
      jsonb_path_exists(z.display_payload,'$.**.tab_binding ? (@.label_locator == $loc)',jsonb_build_object('loc',l.locator)))
 WHEN 'unsupported-tag:object' THEN EXISTS(SELECT FROM retrieval_coverage c WHERE c.extraction_id=l.extraction_id
    AND c.locator=l.locator AND c.diagnostic_key='diagram-visual-content-not-indexed' AND c.outcome='excluded')
 WHEN 'unsupported-reference-siblings' THEN EXISTS(SELECT FROM retrieval_coverage c WHERE c.extraction_id=l.extraction_id
    AND c.locator=l.locator AND c.diagnostic_key='ignored-reference-siblings' AND c.outcome='excluded')
 WHEN 'deferred-openapi-viewer' THEN EXISTS(SELECT FROM retrieval_generation g
    CROSS JOIN LATERAL jsonb_array_elements(g.validation_detail->'build'->'manifest'->'viewer_checks') v
    CROSS JOIN LATERAL jsonb_array_elements(v->'dispositions') d
    WHERE g.id=l.generation_id AND (v->>'html_revision_id')::bigint=l.revision_id
          AND d->>'locator'=l.locator AND d->>'outcome'='excluded')
 ELSE false END accounted
 FROM listings l
)
SELECT version, diagnostic_key, count(*) originals,count(*) FILTER(WHERE accounted) accounted,
 string_agg(id::text,',' ORDER BY id) FILTER(WHERE NOT accounted) unmatched
 FROM dispositions GROUP BY 1,2 ORDER BY string_to_array(version,'.')::int[],2;
WITH a AS (SELECT version,kind,revision_id FROM remediation_members WHERE stage='original'),
     b AS (SELECT version,kind,revision_id FROM remediation_members WHERE stage='successor')
SELECT 'missing' kind,* FROM (SELECT * FROM a EXCEPT SELECT * FROM b) m
UNION ALL SELECT 'extra',* FROM (SELECT * FROM b EXCEPT SELECT * FROM a) e;
SELECT id,acquisition_id,status,manifest_digest,
 validation_detail->'build'->'manifest'->>'assembly_policy' assembly_policy,
 jsonb_array_length(validation_detail->'build'->'blockers') blockers,
 validation_detail->'build'->'metrics' metrics
 FROM retrieval_generation ORDER BY id;

WITH labels AS (
 SELECT m.version,m.revision_id,u.id,u.metadata->'tab_binding' b
 FROM remediation_members m JOIN retrieval_unit u USING(extraction_id)
 WHERE m.stage='successor' AND u.metadata ? 'tab_binding'
), passages AS (
 SELECT l.version,l.revision_id,l.id,c.id chunk,
 EXISTS (SELECT FROM retrieval_chunk_slice s JOIN retrieval_block b ON b.id=s.block_id
         WHERE s.chunk_id=c.id AND s.attribution='inherited' AND b.locator=l.b->>'label_locator') has_label
 FROM labels l JOIN retrieval_chunk c ON c.unit_id=l.id
)
SELECT version,count(DISTINCT id) instructional_units,count(*) passages,
 count(*) FILTER(WHERE NOT has_label) missing_label FROM passages GROUP BY 1 ORDER BY 1;
SELECT version,count(DISTINCT c.id) occurrences,
 count(DISTINCT c.id) FILTER (WHERE EXISTS (
    SELECT FROM retrieval_block b WHERE b.extraction_id=m.extraction_id AND
       jsonb_path_exists(b.display_payload,'$.**.diagram ? (@.asset == $asset)',
                         jsonb_build_object('asset',c.detail->>'asset'))
 )) display_markers
 FROM remediation_members m JOIN retrieval_coverage c USING(extraction_id)
 WHERE m.stage='successor' AND c.diagnostic_key='diagram-visual-content-not-indexed' GROUP BY 1 ORDER BY 1;
WITH d AS (SELECT m.version,m.revision_id,c.locator,c.recovered_content
 FROM remediation_members m JOIN retrieval_coverage c USING(extraction_id)
 WHERE m.stage='successor' AND c.diagnostic_key='ignored-reference-siblings')
SELECT version,locator,recovered_content FROM d ORDER BY 1,2;

WITH signatures AS (
 SELECT m.version,m.stage,m.kind,m.revision_id,i.kind identifier_kind,i.value,i.context_key,i.attribution,i.locator,count(*) n
 FROM remediation_members m JOIN retrieval_identifier i USING(extraction_id) GROUP BY 1,2,3,4,5,6,7,8,9
), old AS (SELECT version,kind,revision_id,identifier_kind,value,context_key,attribution,locator,n FROM signatures WHERE stage='original'),
new AS (SELECT version,kind,revision_id,identifier_kind,value,context_key,attribution,locator,n FROM signatures WHERE stage='successor')
SELECT 'old-only identifiers' evidence,count(*) FROM (SELECT * FROM old EXCEPT SELECT * FROM new) x
UNION ALL SELECT 'new-only identifiers',count(*) FROM (SELECT * FROM new EXCEPT SELECT * FROM old) x;
WITH signatures AS (
 SELECT m.stage,m.version,m.kind,m.revision_id,l.locator,l.literal_text,count(*) n
 FROM remediation_members m JOIN retrieval_literal l USING(extraction_id) GROUP BY 1,2,3,4,5,6
), old AS (SELECT version,kind,revision_id,locator,literal_text,n FROM signatures WHERE stage='original'),
new AS (SELECT version,kind,revision_id,locator,literal_text,n FROM signatures WHERE stage='successor')
SELECT 'old-only literals' evidence,count(*) FROM (SELECT * FROM old EXCEPT SELECT * FROM new) x
UNION ALL SELECT 'new-only literals',count(*) FROM (SELECT * FROM new EXCEPT SELECT * FROM old) x;
WITH evidence AS (
 SELECT m.stage,m.version,m.kind,m.revision_id,b.locator,md5(b.local_text) text_hash,count(*) n
 FROM remediation_members m JOIN retrieval_block b USING(extraction_id)
 WHERE m.kind='openapi' AND split_part(m.version,'.',1)='3'
 GROUP BY 1,2,3,4,5,6
), old AS (SELECT version,kind,revision_id,locator,text_hash,n FROM evidence WHERE stage='original'),
new AS (SELECT version,kind,revision_id,locator,text_hash,n FROM evidence WHERE stage='successor')
SELECT 'OpenAPI 3.1 old-only block projections' evidence,count(*) FROM (SELECT * FROM old EXCEPT SELECT * FROM new) x
UNION ALL SELECT 'OpenAPI 3.1 new-only block projections',count(*) FROM (SELECT * FROM new EXCEPT SELECT * FROM old) x;

WITH counts AS (
 SELECT m.stage,regexp_replace(c.diagnostic_key,':.*$','') code,c.outcome,count(*) n
 FROM remediation_members m JOIN retrieval_coverage c USING(extraction_id)
 GROUP BY 1,2,3
), old AS (SELECT code,outcome,n FROM counts WHERE stage='original'),
new AS (SELECT code,outcome,n FROM counts WHERE stage='successor')
SELECT coalesce(old.code,new.code) code,coalesce(old.outcome,new.outcome) outcome,
 coalesce(old.n,0) old_count,coalesce(new.n,0) new_count
 FROM old FULL JOIN new USING(code,outcome) WHERE old.n IS DISTINCT FROM new.n ORDER BY 1,2;

WITH relevant AS (
 SELECT a.version,a.revision_id,a.source,a.extraction_id og,b.extraction_id next
 FROM remediation_members a JOIN remediation_members b USING(version,acquisition_id,kind,revision_id)
 WHERE a.stage='original' AND b.stage='successor'
), original AS (
 SELECT r.*,c.locator,c.detail, c.recovered_content
 FROM relevant r JOIN retrieval_coverage c ON c.extraction_id=r.og WHERE c.diagnostic_key='unsupported-tag:object'
), next AS (
 SELECT r.version,r.revision_id,r.locator,c.detail->>'asset' asset,
 c.detail->>'visual_content_interpreted' visual
 FROM original r JOIN retrieval_coverage c ON c.extraction_id=r.next AND c.locator=r.locator
   AND c.diagnostic_key='diagram-visual-content-not-indexed'
)
SELECT count(*) dispositions, count(*) FILTER (WHERE visual='false' AND asset IS NOT NULL) expressly_uninterpreted FROM next;
WITH g AS (
 SELECT generation_id,version,acquisition_id,count(*) n FROM remediation_members WHERE stage='successor' GROUP BY 1,2,3
)
SELECT g.version,g.generation_id,g.n,
 (SELECT count(*) FROM retrieval_generation_coverage c WHERE c.generation_id=g.generation_id AND NOT included) missing
 FROM g ORDER BY string_to_array(g.version,'.')::int[];
```

## Final coverage audit and generation validation — 5.5.5.7.9.3

### Retry regression

The failure reproduced independently with
`python -B -m pytest -p no:cacheprovider -q tests/dags/test_dag_integrity.py -k retries`.
The unchanged manual documentation acquisition DAG does not set a
DAG-level retry default. Its single task explicitly uses `retries=0`.
The starter test attempted `None >= 2` before inspecting the task.
This was a stale assertion against the wrong configuration layer and
not an Airflow runtime failure. The corrected test verifies effective
task retries, preserves the minimum of two for general DAGs, and
requires the explicitly identified manual acquisition and retrieval
build DAGs to be unscheduled with exactly their zero-retry task.
DAG implementations and runtime retry behavior stayed unchanged.
The complete isolated PostgreSQL 16 regression run passed **303 tests**.

### Migration and backup

The viewer migration creates a relational verification view and replaces
the existing generation guard function. It creates no new storage
tables, rewrites no data, and preserves the original coverage diagnostics.
PostgreSQL derives each exclusion from the sealed assembly declaration,
the exact generation and pinned acquisition item, the observed
specification resource/revision, output and evidence digests, and the
validated operation inventory. The stored spec inventory, extracted
operation diagnostics, and searchable operation units with chunks must
match exactly. The acquisition-revision path count must also agree with
the extracted path ledger. Empty or inconsistent inventories, absent
or ambiguous associations, mismatched evidence, and failed or
substantive unsupported findings on the shell or spec prevent
recognition. The trigger compares the complete ordered exclusion list
and manifest member array before sealing. Each exclusion records its
own generation and acquisition IDs, so evidence from another
generation cannot be replayed as validation evidence.

The guard retains every original validation check for non-viewer
findings and preserves the older assembly policies. The build record
and generation membership are retained with the final validation
evidence. The validated-state guard seals the entire validation record.
The membership trigger separately rejects subsequent changes.
Integration tests cover valid validation, wrong diagnostic ID or
digest, wrong OpenAPI revision or acquisition, absent association,
incomplete operations, nonempty shell, unrelated HTML findings,
cross-generation transfer, immutable evidence, and immutable membership.

Before executing DDL, `pg_dump -Fc` produced the local
`/tmp/ri-retrieval-viewer-predeploy-2026-12-11.dump` in the PostgreSQL
container. The 170,068,709-byte archive had 294 TOC entries. Both
`pg_restore --list` and a full read using
`pg_restore --exit-on-error --file=/dev/null` succeeded. SHA-256 was
`13e21bf39db4eccdad36346097589f3716e3942fb06d519a16dc6cae3ac1ca71`.
The authenticated execution used the local PostgreSQL container
and the established role. No database credentials were included in
the audit artifacts.

```powershell
docker exec airflow_daa7a6-space-weather-db-1 pg_dump -w -Fc -U repository_intelligence -d repository_intelligence -f /tmp/ri-retrieval-viewer-predeploy-2026-12-11.dump
docker exec airflow_daa7a6-space-weather-db-1 pg_restore --list /tmp/ri-retrieval-viewer-predeploy-2026-12-11.dump
docker exec airflow_daa7a6-space-weather-db-1 pg_restore --exit-on-error --file=/dev/null /tmp/ri-retrieval-viewer-predeploy-2026-12-11.dump
$migrationPath = 'airflow/include/repository_intelligence/sql/documentation_retrieval_viewer_exclusions.sql'
Get-Content -Raw -LiteralPath $migrationPath | docker exec -i airflow_daa7a6-space-weather-db-1 psql -X -w -v ON_ERROR_STOP=1 -U repository_intelligence -d repository_intelligence
```

Deployment and replay each committed through the migration's transaction
and advisory installation lock. Both runs produced view-definition MD5
`7d6b3ad50b193aa55a613bda67f6e55d` and guard-definition MD5
`b14055d8cb6bf6525500f9853f7881d7`. Row counts and unordered row-content
checksums across the 16 checked relations matched exactly before and
after replay. The checked relations included all source, acquisition,
revision and observation tables, extraction profiles, attempts,
bundles, raw coverage, generation manifests, members, exceptions and
publication pointers. The profile and original-build digests are in
the previous section.

### Audit and seal results

The read-only final audit independently enumerated the authored
method/path pairs from stored YAML and matched all 915 searchable
operations. The canonical build digests and ordered member tuples
matched for all 16 generations. The eight successors have all 1,813
HTML and 14 OpenAPI members, with zero missing bundles or out-of-snapshot
members. All 275 original findings matched their expected successors.
The audit found zero failed coverage records, unexplained candidates,
duplicate owners for the same source block locator, or searchable
units without chunks.

The 14 raw viewer findings remain unsupported in the immutable HTML
bundles and are accounted for only in the sealed successor evidence.
Reparsing the pinned HTML independently confirmed each viewer was an
empty shell. All 26 SVG findings retain an explicit visual-only
limitation. The stored fallback text and references remain available,
and the audit does not claim that visual-only content was interpreted.
The eight historical 3.0 sibling values remain authored evidence.
The four previously misleading nullable combinations were absent from
effective projections, and authoritative target fields and 3.1
projections were preserved. The remaining oversize and zero-chunk
observations have recorded structural explanations. None require a
coverage exception or further disposition at this checkpoint.

| Successor | Acquisition | Raw viewer diagnostics | Sealed viewer exclusions | Diagram limitations | Zero-chunk HTML revisions | Validation digest |
| --- | --- | --- | --- | --- | --- | --- |
| 9 | 23 | 1 | 1 | 1 | 6 | `7b0765d375bc2cfde40322678c900ca9cd8535169a9ea3b08fff6b11d69011ab` |
| 10 | 22 | 1 | 1 | 1 | 6 | `3f9f0df00380ab475a6c9a0bac9456e556155f5ef5ac7a5a472dad4cb9be6148` |
| 11 | 21 | 2 | 2 | 1 | 3 | `66d715f1505772a125ee4cb3771659bc604f4cface23f921be781827b9a60b6a` |
| 12 | 20 | 2 | 2 | 1 | 3 | `f5c3e4dfe45902af794c990f9d2929b239e6dce951816158852e01200935299e` |
| 13 | 19 | 2 | 2 | 1 | 3 | `03a0203fc7e11594be294520fd3e7553d4460835a0e5d81985e72a669be5e944` |
| 14 | 18 | 2 | 2 | 1 | 3 | `1ffc9b6f8248584a31e55aea3d780e1417a0e2f434ef03d48c09198d2a3de28b` |
| 15 | 33 | 2 | 2 | 8 | 3 | `749cf66fcb4c3bfc8b495c0df0305ee716acf67dd5c6f0c58dc7c063c1f11c6b` |
| 16 | 34 | 2 | 2 | 12 | 3 | `0963ebe6ea3b4cc2453d6b46128dbea9fd6c7c6d832457c1aafe44a5889ee18f` |

The seal operation used `RetrievalDatabase.validate_assembled_generation`
with the audited build digest, generation-specific HTML audit, and no
coverage exception IDs. It obtained each generation's worker ownership
lock and used the approved transactional storage path. Each final
validation digest was independently recomputed from its sealed payload
and matched the value stored in PostgreSQL. The original eight
generations remain unchanged and unpublished. All successors are
validated and unpublished. The active publication table is empty,
and retrieval selection returns pending for all eight releases.

### Reproduce the final audit

Use the membership, disposition, exact literal, and reference checks
in the previous sections. The following query verifies the live
generation binding for each exclusion and summarizes the independent
operation inventories that PostgreSQL accepted.

```sql
SELECT generation_id, count(*) AS viewer_exclusions,
       sum((evidence->>'operation_count')::int) AS operations
FROM retrieval_verified_viewer_exclusion
GROUP BY generation_id ORDER BY generation_id;

SELECT id, acquisition_id, status, manifest_digest,
       validation_detail->'build'->>'digest' AS build_digest,
       jsonb_array_length(validation_detail->'viewer_exclusions') AS sealed_viewers,
       first_published_at
FROM retrieval_generation ORDER BY id;

SELECT version, acquisition_id, generation_id
FROM retrieval_current_publication WHERE package = 'apache-airflow'
ORDER BY string_to_array(version,'.')::int[];

SELECT m.generation_id, count(*) AS unresolved
FROM retrieval_generation_member m JOIN retrieval_coverage c USING (extraction_id)
LEFT JOIN retrieval_verified_viewer_exclusion v
  ON v.generation_id = m.generation_id AND v.coverage_id = c.id
WHERE m.generation_id BETWEEN 9 AND 16 AND v.coverage_id IS NULL
  AND (c.outcome = 'failed' OR (c.substantive AND c.outcome = 'unsupported'))
GROUP BY m.generation_id;
```

For the preservation comparison, set the session time zone to UTC and
compute `count(*)` and
`md5(string_agg(h,'-' ORDER BY h))` over
`SELECT md5(to_jsonb(t)::text) AS h FROM <relation> t`.
For the HTML validation input, execute this query with the exact
generation ID via the PostgreSQL adapter.

```sql
WITH sources AS (
 SELECT e.id,e.html_revision_id
 FROM retrieval_generation_member m JOIN retrieval_extraction e ON e.id=m.extraction_id
 WHERE m.generation_id=%(generation)s AND e.html_revision_id IS NOT NULL
), unit_counts AS (
 SELECT u.kind,count(*) total,count(*) FILTER(WHERE u.searchable) searchable
 FROM sources s JOIN retrieval_unit u ON u.extraction_id=s.id GROUP BY u.kind
), chunk_counts AS (
 SELECT u.kind,count(*) total FROM sources s JOIN retrieval_chunk p ON p.extraction_id=s.id
 JOIN retrieval_unit u ON u.id=p.unit_id GROUP BY u.kind
), findings AS (
 SELECT c.*,v.coverage_id IS NOT NULL AS accounted FROM sources s JOIN retrieval_coverage c ON c.extraction_id=s.id
 LEFT JOIN retrieval_verified_viewer_exclusion v ON v.generation_id=%(generation)s AND v.coverage_id=c.id
)
SELECT jsonb_build_object(
 'unit_distribution', (SELECT jsonb_object_agg(kind,jsonb_build_object('total',total,'searchable',searchable)) FROM unit_counts),
 'chunk_distribution', (SELECT jsonb_object_agg(kind,total) FROM chunk_counts),
 'unsupported', (SELECT count(*) FROM findings WHERE substantive AND outcome='unsupported' AND NOT accounted),
 'raw_unsupported', (SELECT count(*) FROM findings WHERE substantive AND outcome='unsupported'),
 'failures', (SELECT count(*) FROM findings WHERE outcome='failed'),
 'anchor_diagnostics', (SELECT count(*) FROM findings WHERE diagnostic_key IN ('citation-fallback','release-entry-citation-fallback')
                         OR starts_with(diagnostic_key,'duplicate-anchor:')),
 'oversized', (SELECT count(*) FROM findings WHERE starts_with(diagnostic_key,'oversized:')),
 'exclusions', (SELECT count(*) FROM findings WHERE outcome='excluded'),
 'viewer_exclusions', (SELECT count(*) FROM findings WHERE accounted),
 'visual_only_diagram_limitations', (SELECT count(*) FROM findings WHERE diagnostic_key='diagram-visual-content-not-indexed'),
 'zero_chunk_documents', (SELECT count(*) FROM sources s WHERE NOT EXISTS (
     SELECT FROM retrieval_chunk c WHERE c.extraction_id=s.id)),
 'duplicate_ownership', (SELECT count(*) FROM (
     SELECT t.extraction_id,t.locator FROM sources s JOIN retrieval_block t ON t.extraction_id=s.id
     GROUP BY 1,2 HAVING count(DISTINCT t.owner_id)>1) duplicates),
 'unexplained_candidates', (SELECT count(*) FROM findings WHERE starts_with(diagnostic_key,'unexplained')),
 'unexpected_searchable_zero_chunks', (SELECT count(*) FROM sources s JOIN retrieval_unit u ON u.extraction_id=s.id
     WHERE u.searchable AND NOT EXISTS (SELECT FROM retrieval_chunk c WHERE c.unit_id=u.id))
);
```

In the Airflow scheduler runtime, use
`Connection.get_connection_from_secrets("repository_intelligence_db")`
with the existing `RetrievalPostgresHook` to obtain the approved
psycopg2 connection factory. Supply the pinned generation ID,
pre-validation build digest, and audited JSON to
`RetrievalDatabase(hook.get_conn).validate_assembled_generation(...)`.
Before invoking the interface, independently compare the planned and
actual revision and operation sets and recompute each build digest with
`digest_json`. After sealing, recompute `digest_json(validation_detail)`
and verify its preserved build digest, exact viewer-evidence array,
and empty exception list. The validation command does not publish.
