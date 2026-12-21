# System Flowchart

    Load JSON -> Validate inputs (reject NaN/Inf/invalid) -> Build LP -> Run HiGHS
                                      |
                              Optimal solution?
                               /           \
                             No             Yes
                             |               |
                         Stop/error     Independent QC
                                   (own validation + recompute)
                                             |
                                          QC passed?
                                          /       \
                                        No         Yes
                                        |           |
                                    Stop/error  Verify QC-approved quantity snapshot
                                                    |
                                           Exact quantities match?
                                               /       \
                                             No         Yes
                                             |           |
                                         Stop/error  Simulate nine stages
                                                         |
                                                     Any failure?
                                                     /        \
                                                   Yes        No
                                                   |           |
                                               Stop/error  Final report

Manufacturing requires the exact validated quantity snapshot from QC.
All manufacturing stages are software simulations. No physical equipment is controlled.
