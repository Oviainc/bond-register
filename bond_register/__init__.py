"""Bond Register: Cautionnement Tenu (IDEA #50 in the OVIA
income-ideas programme).

Reads a CSV of one contractor's or one broker book's surety
bonds plus a limits config, and keeps the register the bond
business runs on: capacity committed against the surety's
granted single-project and aggregate limits, renewal and
continuation countdowns, release candidates on completed
projects with the capacity they trap, and premiums billed on
bonds that are no longer live. Produces a dated register plus
a release chase list per contractor. Local only: files in,
files out, nothing is sent anywhere and no surety system is
called. The surety alone underwrites and releases; a human
approves each chase pack before anything leaves.
"""

__version__ = "0.1.0"
