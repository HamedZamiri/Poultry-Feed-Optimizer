# System Flowchart

    Load JSON -> Validate inputs (reject NaN/Inf/invalid) -> Build LP -> Run HiGHS
                                      |
                              Optimal solution?
                               /           \\
                             No             Yes
                             |               |
                         Stop/error     Independent QC
                                   (own validation + recompute)
                                             |
                                          QC passed?
                                          /       \\
                                        No         Yes
                                        |           |
                                    Stop/error  Gate check, then simulate nine stages
                                                    |
                                                Any failure?
                                                /        \\
                                              Yes        No
                                              |           |
                                          Stop/error  Final report

All manufacturing stages are software simulations. No physical equipment is controlled.
