import warnings
warnings.filterwarnings("ignore")
from shapely.geometry import Point, Polygon
from shapely.ops import unary_union

def test_nested_polygons():
    # Create valid polygons
    # 1. Outer Square (100x100)
    outer = Polygon([(0,0), (100,0), (100,100), (0,100)])
    # 2. Inner Square (Hole) (20x20)
    inner = Polygon([(40,40), (60,40), (60,60), (40,60)])
    
    print(f"Outer Area: {outer.area}")
    print(f"Inner Area: {inner.area}")
    
    polygons = [outer, inner]
    
    # Current Logic: unary_union
    merged = unary_union(polygons)
    print(f"Merged Area (unary_union): {merged.area}")
    
    expected_area = outer.area - inner.area
    
    if abs(merged.area - outer.area) < 1e-4:
        print("FAIL: Inner polygon was swallowed (Union). Details lost.")
    elif abs(merged.area - expected_area) < 1e-4:
        print("SUCCESS: Inner polygon created a hole.")
    else:
        print(f"UNKNOWN: Area is {merged.area}")

    # Proposed Logic
    print("\nTesting Proposed Logic (Area Sort + Containment)...")
    polygons.sort(key=lambda p: p.area, reverse=True)
    custom_merged = Polygon()
    
    for p in polygons:
        if custom_merged.is_empty:
            custom_merged = p
            continue
            
        # Check containment (intersection area approx equal to p area)
        intersection = custom_merged.intersection(p)
        if intersection.area >= p.area * 0.99:
            # P is inside -> Subtract
            print(f"Subtracting polygon of area {p.area}")
            custom_merged = custom_merged.difference(p)
        else:
            # P is outside/overlapping -> Union
            print(f"Unioning polygon of area {p.area}")
            custom_merged = custom_merged.union(p)
            
    print(f"Custom Merged Area: {custom_merged.area}")
    if abs(custom_merged.area - expected_area) < 1e-4:
        print("SUCCESS: Custom logic preserved the hole.")
    else:
        print("FAIL: Custom logic did not produce expected area.")

def test_bullseye():
    print("\nTesting Bullseye (Outer -> Middle -> Inner)...")
    # Outer (100x100) - 10000
    p1 = Polygon([(0,0), (100,0), (100,100), (0,100)]) 
    # Middle (60x60) - 3600
    p2 = Polygon([(20,20), (80,20), (80,80), (20,80)])
    # Inner (20x20) - 400
    p3 = Polygon([(40,40), (60,40), (60,60), (40,60)])
    
    # Expected: (10000 - 3600) + 400 = 6400 + 400 = 6800
    expected = 6800
    
    polygons = [p1, p2, p3]
    polygons.sort(key=lambda p: p.area, reverse=True)
    
    custom_merged = Polygon()
    for p in polygons:
        if custom_merged.is_empty:
            custom_merged = p
            continue
            
        intersection = custom_merged.intersection(p)
        # Check if P is MAINLY inside the CURRENT SOLID
        if intersection.area >= p.area * 0.99:
            custom_merged = custom_merged.difference(p)
        else:
            custom_merged = custom_merged.union(p)
            
    print(f"Bullseye Custom Area: {custom_merged.area}")
    print(f"Expected: {expected}")
    
    if abs(custom_merged.area - expected) < 1e-4:
        print("SUCCESS: Bullseye handled correctly.")
    else:
        print("FAIL: Bullseye incorrect.")

if __name__ == "__main__":
    test_nested_polygons()
    test_bullseye()
