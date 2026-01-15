from converter import load_svg, process_geometry, export_stl
import os

def test_headless():
    input_file = "test_circle.svg"
    
    print(f"Loading {input_file}...")
    poly, lines, stats = load_svg(input_file)
    print(f"Loaded polygon bounds: {poly.bounds}")
    
    # TEST 1: Standard Mode
    print("\n--- TEST 1: Standard Mode ---")
    try:
        mesh = process_geometry(poly, thickness=2.0, target_size_mm=50.0, add_loop=True, cookie_mode=False)
        print(f"Mesh volume: {mesh.volume:.2f}")
        print(f"Vertices: {len(mesh.vertices)}, Faces: {len(mesh.faces)}")
        if len(mesh.vertices) == 0:
            print("FAILURE: Mesh is empty!")
        else:
            print("SUCCESS: Mesh generated.")
    except Exception as e:
        print(f"FAILURE: Exception {e}")

    # TEST 2: Cookie Cutter Mode
    print("\n--- TEST 2: Cookie Cutter Mode ---")
    try:
        # Lip Height = backing_thickness = 2.0
        # Lip Width = lip_width = 1.5
        mesh = process_geometry(poly, thickness=10.0, target_size_mm=50.0, add_loop=False, cookie_mode=True, wall_thickness=1.5, backing_thickness=2.0, lip_width=1.5)
        print(f"Mesh volume: {mesh.volume:.2f}")
        print(f"Vertices: {len(mesh.vertices)}, Faces: {len(mesh.faces)}")
        if len(mesh.vertices) == 0:
            print("FAILURE: Mesh is empty!")
        else:
            print("SUCCESS: Mesh generated.")
    except Exception as e:
        print(f"FAILURE: Exception {e}")

if __name__ == "__main__":
    test_headless()
