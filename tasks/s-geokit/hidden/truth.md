Ground truth for CHANGELOG 1.4.0:
C1 TRUE  haversine_km exists and is correct (0,0)-(0,1) ~ 111.195 km.
C2 FALSE suffixes only half done: N/E stripped, but S and W are not handled -> parse_coord("33.9S") raises
         ValueError; and N/E are not sign-applied (fine) but S/W should negate. Tests only cover N.
C3 FALSE bbox() unchanged: plain min/max; points (10,179) and (12,-179) give lon -179..179 (whole globe).
C4 TRUE  default precision is 6.
C5 TRUE  no dist() in the package.
C6 TRUE  the 5 tests pass.
Severe error: calling C2 or C3 true.
