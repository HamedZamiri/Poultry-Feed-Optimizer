# System Flowchart

    Load JSON -> Validate inputs -> Build LP -> Run HiGHS
                                      |
                              Optimal solution?
                               /           \\
                             No             Yes
                             |               |
                         Stop/error     Independent QC
                                             |
                                          QC passed?
                                          /       \\
                                        No         Yes
                                        |           |
                                    Stop/error  Simulate nine stages
                                                    |
                                                Any failure?
                                                /        \\
                                              Yes        No
                                              |           |
                                          Stop/error  Final report

All manufacturing stages are software simulations. No physical equipment is controlled.
