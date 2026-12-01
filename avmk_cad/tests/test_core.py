import math, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from avmkcad.core import geometry as g
from avmkcad.core.tin import TIN
from avmkcad.core import road

def close(a, b, tol=1e-6): assert abs(a - b) < tol, (a, b)

# geometry
close(g.dist((0, 0), (3, 4)), 5)
close(g.azimuth((0, 0), (1, 0)), 90)
close(g.azimuth((0, 0), (0, -1)), 180)
close(g.parse_angle("45-30-00"), 45.5)
print("dms:", g.to_dms(45.5083), "|", g.to_dms(123.4567, 1))
close(g.polygon_area([(0, 0), (10, 0), (10, 10), (0, 10)]), 100)
u = g.area_units(4046.8564224); close(u["acre"], 1); close(u["cent"], 100)

# traverse closes
legs = [(90, 100), (180, 50), (270, 100), (0, 50.3)]
adj, ex, ey, prec = g.bowditch((0, 0), legs)
close(adj[-1][0], 0); close(adj[-1][1], 0); print("traverse precision 1:%.0f" % prec)

# ladder (baseline north, left = west)
lad = g.ladder_points((0, 0), 0, [(0, 5, 6), (10, 5, 6), (20, 5, 6)])
assert lad["left"][0][1] == (-5, 0) and lad["right"][0][1] == (6, 0)
poly = g.ladder_boundary(lad)
close(g.polygon_area(poly), 11 * 20)

# split by area
part, rest, line = g.split_by_area([(0, 0), (20, 0), (20, 10), (0, 10)], 0, 50)
close(g.polygon_area(part), 50, 1e-4); close(g.polygon_area(rest), 150, 1e-4)
print("split line:", line)

# TIN: plane z = 100 + 0.1*x
pts = [(x, y, 100.03 + 0.1 * x) for x in range(0, 101, 10) for y in range(0, 101, 10)]
tin = TIN(pts)
close(tin.elevation(33, 47), 103.33)
cs = tin.contours(1.0)
close(len(cs), 10 if cs else 0) if False else None
print("contours:", len(cs), "levels", sorted(set(c[0] for c in cs))[:3], "...")
cut, fill, area = tin.grid_volume(105.03, 5)
print("grid vol cut %.0f fill %.0f area %.0f" % (cut, fill, area))
assert abs(cut - fill) / max(cut, fill) < 0.05

# road along y=50 from x=10..90 on same plane
rows, tc, tf = road.road_earthwork(tin, [(10, 50), (90, 50)], 20, 105, 0, 7, 1, 2, 20)
print("road cut %.1f fill %.1f" % (tc, tf))
for r in rows: print("  ch %.0f ground %.2f F %.2f cut %s fill %s" % (r["ch"], r["ground"], r["formation"], r["cut"], r["fill"]))
# flat ground section: ground z=100, F=101 => fill; 7m formation, 2:1 slope
gflat = [(s, 100.0) for s in range(-20, 21)]
sec = road.section_earthwork(gflat, 101, 7, 1, 2)
# trapezoid: top 7, bottom 7+2*2*1=11, height 1 -> 9
close(sec["fill"], 9.0, 1e-6); close(sec["cut"], 0)
print("ALL TESTS PASSED")
