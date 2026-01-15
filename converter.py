import numpy as np
import trimesh
from svgelements import SVG, Path, Shape, Move, Line, CubicBezier, QuadraticBezier, Arc
from shapely.geometry import Polygon, MultiPolygon, LineString, MultiLineString
from shapely.ops import unary_union, linemerge
import io

def load_svg(file_path):
    """
    Parses an SVG file and extracts geometry.
    Returns: (merged_polygon, list_of_linestrings)
    """
    try:
        svg = SVG.parse(file_path)
    except Exception as e:
        raise ValueError(f"Failed to parse SVG: {e}")

    polygons = []
    lines = []
    
    # Iterate through elements to find paths/shapes
    for element in svg.elements():
        try:
            if isinstance(element, (Path, Shape)):
                # Convert to Path if it's a specific shape (Circle, Rect, etc)
                if not isinstance(element, Path):
                    path_obj = Path(element)
                else:
                    path_obj = element
                
                path_obj.reify()
                
                # Render to polyline (Handling subpaths/moves)
                subpaths_points = []
                current_points = []
                
                for segment in path_obj:
                    try:
                        # 1. Check for Move command (Explicit subpath break)
                        if isinstance(segment, Move):
                             if current_points:
                                 subpaths_points.append(current_points)
                                 current_points = []
                             # A Move segment doesn't look like a line, it just changes position.
                             # We don't sample it. But we should record the start point for the next segment?
                             # svgelements handles connectivity. We just need to break continuity here.
                             continue
                             
                        length = segment.length()
                        if length == 0: continue
                        
                        # Resolution: 0.5 units
                        num_samples = int(length / 0.5) + 1
                        num_samples = max(2, num_samples)
                        
                        for i in range(num_samples):
                            t = i / (num_samples - 1)
                            pt = segment.point(t)
                            
                            # Avoid duplication if continuous
                            if current_points and i == 0:
                                last_stored = current_points[-1]
                                if (pt.x, -pt.y) == last_stored:
                                     continue
                            
                            current_points.append((pt.x, -pt.y))
                            
                    except Exception as err:
                        pass
                
                if current_points:
                    subpaths_points.append(current_points)
                
                if not subpaths_points: continue

                # Process each subpath
                for points in subpaths_points:
                    # Determine if Closed (Polygon) or Open (Line)
                    is_closed = False
                    if len(points) > 2:
                        # Check distance between start and end
                        dist = ((points[0][0]-points[-1][0])**2 + (points[0][1]-points[-1][1])**2)**0.5
                        if dist < 1.0: # Tolerance for closure
                            is_closed = True
                    
                    if is_closed and len(points) > 2:
                        # Force exact closure
                        if points[0] != points[-1]:
                             points.append(points[0])
                        
                        poly = Polygon(points)
                        if not poly.is_valid:
                            poly = poly.buffer(0)
                        if poly.area > 1e-4:
                            polygons.append(poly)
                    elif len(points) >= 2:
                        # It's a line
                        line = LineString(points)
                        if line.length > 0.1:
                            lines.append(line)

        except Exception as e:
            print(f"Skipping element: {e}")
            continue

    if not polygons:
        # If no polygons found (only lines?), create a dummy or raise?
        # User might upload just lines? Unlikely for main shape.
        # But if they do, we can't create a cookie cutter base.
        # Let's hope there's at least one closed shape.
        pass
        
    print(f"Stats: {len(polygons)} polygons, {len(lines)} lines found.")
    
    if not polygons:
        print("Warning: No polygons found in SVG.")
        
    # Merge lines if possible (e.g. continuous strokes split into segments)
    if lines:
        try:
            merged_lines_geom = linemerge(lines)
            if hasattr(merged_lines_geom, 'geoms'):
                lines = list(merged_lines_geom.geoms)
            else:
                lines = [merged_lines_geom]
            print(f"Lines after merge: {len(lines)}")
        except Exception as e:
            print(f"Line merge error: {e}")

        # Auto-Detect Shapes from Lines (Polygonize)
        # This allows open paths that visually form a loop to be treated as solid shapes.
        try:
            from shapely.ops import polygonize
            potential_polys = list(polygonize(lines))
            new_polys_found = []
            
            for poly in potential_polys:
                if poly.is_valid and poly.area > 5.0: # Minimum area threshold to avoid noise
                    new_polys_found.append(poly)
            
            if new_polys_found:
                print(f"Auto-polygonized {len(new_polys_found)} shapes from lines.")
                polygons.extend(new_polys_found)
                # Note: We do NOT remove them from 'lines' currently. 
                # This results in them being BOTH shapes (holes/islands) AND lines (embossed).
                # This might be desired? Or maybe duplicative?
                # If they become holes, the yellow line outline is nice.
        except Exception as e:
            print(f"Polygonize error: {e}")

        # FORCE CLOSE: For open paths that didn't form loops (e.g. U-shapes), 
        # try closing them explicitly. If they form a significant area, assume they are shapes.
        for line in lines:
            try:
                # Attempt to close
                if len(line.coords) > 2:
                    p = Polygon(line.coords)
                    if not p.is_valid:
                        p = p.buffer(0)
                    
                    # Heuristic: If Area is significant (> 20), it's a Shape (e.g. Acorn Bottom).
                    # Check if it's already in polygons (roughly)
                    is_duplicate = False
                    for existing in polygons:
                        if existing.intersection(p).area > p.area * 0.9:
                            is_duplicate = True
                            break
                    
                    if not is_duplicate and p.is_valid and p.area > 20.0:
                        print(f"Force-closed line to polygon (Area: {p.area})")
                        polygons.append(p)
            except:
                pass
        
        # Note: We technically kept ALL lines in 'lines' list by iterating original list.
        # This preserves them as Details. This is desired.

    # Merging Logic with Hole Preservation
    final_polygons = []
    if polygons:
        # Sort by area (largest first) to handle nesting
        polygons.sort(key=lambda p: p.area, reverse=True)
        
        # In the new logic, we want to maintain SEPARATE polygons for tiles (Mosaic),
        # but merge them only if one is a HOLE in another.
        # If they are just touching (disjoint), keep them separate.
        
        for p in polygons:
            if not final_polygons:
                final_polygons.append(p)
                continue
            
            # Check if p is inside any existing polygon (Hole)
            is_hole = False
            for i, existing in enumerate(final_polygons):
                try:
                    intersection = existing.intersection(p)
                    # If p is effectively inside 'existing'
                    if p.area > 0 and intersection.area >= p.area * 0.95:
                        # Subtract p from existing
                        final_polygons[i] = existing.difference(p)
                        is_hole = True
                        print(f"  Subtracting Hole (Area={p.area:.1f})")
                        break
                except Exception as e:
                    print(f"  Merge Check Error: {e}")
            
            if not is_hole:
                # It's a new tile/island. Add it.
                final_polygons.append(p)

    merged_poly = MultiPolygon(final_polygons) if final_polygons else None

    # NOTE: We removed the "Extract Boundary as Line" logic because the user wants Gaps, not Ridges.
    # The gaps are created in process_geometry via shrinking.

    stats = {
        "polygons": len(final_polygons) if final_polygons else 0,
        "lines": len(lines) if lines else 0,
        "merged_lines": len(lines) if lines else 0
    }
    return merged_poly, lines, stats

def process_geometry(shapely_geom, detail_lines=None, thickness=2.0, detail_thickness=0.8, backing_thickness=0.0, target_size_mm=None, add_loop=True, loop_size_mm=3.0, loop_positions=None, cookie_mode=False, wall_thickness=1.0, lip_width=1.5):
    """
    Converts 2D Shapely geometry to a 3D Trimesh object.
    target_size_mm: The desired size of the longest dimension of the shape in mm.
    detail_lines: List of LineString/MultiLineString for internal details.
    detail_thickness: Height of detail lines (usually smaller or equal to thickness).
    backing_thickness: Height of the solid backing layer (0.0 to disable).
    cookie_mode: If True, generates a hollow cutting wall around the silhouette.
    wall_thickness: Thickness of the cutting wall in mm.
    lip_width: Width of the lip/flange at the base in mm.
    """
    from shapely.geometry import Point, MultiPolygon, Polygon
    from shapely.affinity import scale as scale_geom
    
    # 1. Scale Logic
    scale_val = 1.0
    if target_size_mm is not None and target_size_mm > 0:
        minx, miny, maxx, maxy = shapely_geom.bounds
        width = maxx - minx
        height = maxy - miny
        
        current_max = max(width, height)
        if current_max > 0:
            scale_val = target_size_mm / current_max
            shapely_geom = scale_geom(shapely_geom, xfact=scale_val, yfact=scale_val, origin='center')
            
            # Scale detail lines
            if detail_lines:
                # We need to scale relative to the SAME center as the main geom
                cx = (minx + maxx) / 2
                cy = (miny + maxy) / 2
                scaled_lines = []
                for line in detail_lines:
                     # Scale using the center of the main polygon, NOT the line's center
                     # shapely.affinity.scale with origin=(cx, cy)
                     s_line = scale_geom(line, xfact=scale_val, yfact=scale_val, origin=(cx, cy))
                     scaled_lines.append(s_line)
                detail_lines = scaled_lines

    # --- COOKIE CUTTER MODE ---
    if cookie_mode:
        try:
            # 1. Create Silhouette (Union of all tiles -> Solid Plate)
            # 1. Create Silhouette (Union of all tiles -> Solid Plate)
            # We want the OUTER boundary.
            # First, buffer to merge touching tiles
            initial_merge = shapely_geom.buffer(0.01).buffer(-0.01)
            
            # Union to single geometry (Polygon or MultiPolygon)
            combined = unary_union(initial_merge)
            
            # FILL HOLES: Create new Polygons using ONLY the exterior ring.
            filled_polys = []
            if isinstance(combined, MultiPolygon):
                for p in combined.geoms:
                    if p.area > 1e-4:
                        filled_polys.append(Polygon(p.exterior))
            elif isinstance(combined, Polygon):
                if combined.area > 1e-4:
                    filled_polys.append(Polygon(combined.exterior))
            
            # Re-union the filled polygons (in case filling them makes them overlap)
            backing_silhouette = unary_union(filled_polys)
                
            # If still MultiPolygon (disjoint islands), that's fine, we wall them all.
            
            # 2. Create Wall
            # Outer Wall = Buffer(Thickness) - Original
            # No, usually a cookie cutter wall is centered on the line or outside?
            # User said "thickness of the cutter".
            # Let's do an OUTWARD offset for the wall, so the inner edge matches the design.
            
            # Use 'wall_thickness' (default 1mm, slider 0-2mm).
            if wall_thickness <= 0:
                print("Warning: Wall thickness is 0. Returning empty mesh.")
                return trimesh.Trimesh()

            # Create the Wall Geometry (2D)
            # Wall = (Silhouette + WallThick) - Silhouette
            outer_shell = backing_silhouette.buffer(wall_thickness, join_style=1) # 1=Round, 2=Mitre
            wall_geom = outer_shell.difference(backing_silhouette)
            
            # 3. Create Lip (Flange)
            # Lip Height is controlled by 'backing_thickness' (repurposed UI slider)
            lip_height = backing_thickness
            lip_meshes = []
            
            if lip_height > 0 and lip_width > 0:
                # Lip is wider than wall. 
                # Extension = lip_width
                # Outer Lip Boundary = backing_silhouette.buffer(wall_thickness + lip_width)
                # Inner Lip Boundary = backing_silhouette (or slightly inside? No, usuall flush with wall inside or outside?)
                # User request: "add a 1.5mm lip to the back... easiest if it's on the outside"
                # Let's make the lip start at the wall's inner edge and go OUTWARD to wall_thickness + lip_width
                
                # Wall Geom was: outer_shell - backing_silhouette
                # where outer_shell = backing_silhouette.buffer(wall_thickness)
                
                lip_outer = backing_silhouette.buffer(wall_thickness + lip_width, join_style=1)
                lip_geom = lip_outer.difference(backing_silhouette)
                
                if lip_geom.is_valid and lip_geom.area > 1e-6:
                     # Handle MultiPolygon
                    geoms_to_extrude = []
                    if isinstance(lip_geom, MultiPolygon):
                        geoms_to_extrude = list(lip_geom.geoms)
                    else:
                        geoms_to_extrude = [lip_geom]
                        
                    for g in geoms_to_extrude:
                        if g.area > 1e-6:
                            m = trimesh.creation.extrude_polygon(g, height=lip_height)
                            lip_meshes.append(m)

            # 4. Extrude Wall
            # Height = 'thickness' (User slider "Thickness")
            wall_mesh = None
            if wall_geom.is_valid and wall_geom.area > 1e-6:
                # Handle MultiPolygon extrusion
                geoms_to_extrude = []
                if isinstance(wall_geom, MultiPolygon):
                    geoms_to_extrude = list(wall_geom.geoms)
                else:
                    geoms_to_extrude = [wall_geom]
                
                wall_parts = []
                for g in geoms_to_extrude:
                    if g.area > 1e-6:
                        m = trimesh.creation.extrude_polygon(g, height=thickness)
                        wall_parts.append(m)
                
                if wall_parts:
                    wall_mesh = trimesh.util.concatenate(wall_parts)
            
            # Combine Wall and Lip
            components = []
            if wall_mesh: components.append(wall_mesh)
            if lip_meshes: components.extend(lip_meshes)
            
            if components:
                return trimesh.util.concatenate(components)
            else:
                return trimesh.Trimesh()

        except Exception as e:
            print(f"Cookie Cutter Generation Error: {e}")
            import traceback
            traceback.print_exc()
            return trimesh.Trimesh()
    
    # --- END COOKIE CUTTER MODE ---


            # Scale manual loop coordinates
    
    # 2. Mosaic / Gap Logic
    # To create gaps between tiles, we shrink the polygons slightly.
    # But we need the ORIGINAL (Unshrunk) for the Backing to be solid.
    
    # Create Backing Silhouette (Union of all tiles -> Solid Plate)
    backing_silhouette = shapely_geom.buffer(0.01).buffer(-0.01) # Small buffer to heal edges
    if isinstance(backing_silhouette, MultiPolygon):
        backing_silhouette = unary_union(backing_silhouette)

    # Shrink Tiles for Main Extrusion (Creates Gaps)
    # Gap Size: 0.2mm total (0.1mm shrink per side)
    gap_shrink = 0.1
    tile_geom = shapely_geom.buffer(-gap_shrink)
    
    # Also shrink the backing silhouette so it is flush with the outer edge of the tiles
    # behaving like the user expects (no lip)
    if gap_shrink > 0:
        backing_silhouette = backing_silhouette.buffer(-gap_shrink)
    
    # Use the SHRUNK tiles for the main shape
    shapely_geom = tile_geom

    # 3. Determine Loop Position (Using Backing Silhouette dims for consistency)
    if loop_positions:
        scaled_positions = []
        cx = (minx + maxx) / 2
        cy = (miny + maxy) / 2
        for (lx, ly) in loop_positions:
            nlx = cx + (lx - cx) * scale_val
            nly = cy + (ly - cy) * scale_val
            scaled_positions.append((nlx, nly))
        loop_positions = scaled_positions
    
    # 2. Add Loop/Hole in 2D
    # We apply the loop to BOTH the Tiles and the Backing Silhouette
    final_positions = [] 
    if add_loop:
        target_positions = loop_positions if loop_positions else []
        
        if not target_positions:
            minx, miny, maxx, maxy = backing_silhouette.bounds # Use backing bounds
            center_x = (minx + maxx) / 2
            top_y = maxy
            
            inner_radius = loop_size_mm / 2
            wall_thickness = 1.2
            outer_radius_val = inner_radius + wall_thickness
            
            overlap = outer_radius_val * 0.3
            place_x = center_x
            place_y = top_y - overlap + outer_radius_val
            
            target_positions.append((place_x, place_y))
        
        final_positions = target_positions

        for (px, py) in target_positions:
            p = Point(px, py)
            
            # Apply to Tiles
            is_inside = shapely_geom.intersects(p)
            inner_radius = loop_size_mm / 2
            wall_thickness = 1.2
            outer_radius_val = inner_radius + wall_thickness

            if is_inside:
                hole_radius = loop_size_mm / 2
                circle = p.buffer(hole_radius, resolution=32)
                shapely_geom = shapely_geom.difference(circle)
            else:
                annulus = p.buffer(outer_radius_val, resolution=32).difference(
                    p.buffer(inner_radius, resolution=32)
                )
                shapely_geom = shapely_geom.union(annulus)
            
            # Apply to Backing
            is_inside_back = backing_silhouette.intersects(p)
            if is_inside_back:
                 circle = p.buffer(loop_size_mm / 2, resolution=32)
                 backing_silhouette = backing_silhouette.difference(circle)
            else:
                 # Add annulus loop to backing too? Or just solid?
                 # Usually loop is solid on backing.
                 annulus = p.buffer(outer_radius_val, resolution=32).difference(
                    p.buffer(inner_radius, resolution=32)
                 )
                 backing_silhouette = backing_silhouette.union(annulus)

    # 3. Extrude Base (Tiles)
    try:
        if not shapely_geom.is_valid:
            shapely_geom = shapely_geom.buffer(0)
        
        base_meshes = []
        geoms_to_extrude = []
        
        if isinstance(shapely_geom, MultiPolygon):
            geoms_to_extrude = list(shapely_geom.geoms)
        else:
            geoms_to_extrude = [shapely_geom]
            
        for g in geoms_to_extrude:
             if g.area > 1e-4: 
                 m = trimesh.creation.extrude_polygon(g, height=thickness)
                 base_meshes.append(m)
        
        if not base_meshes:
            # Maybe the shrink killed everything? Warning?
            print("Warning: Tile geometry empty after shrink.")
            mesh = trimesh.Trimesh() # Empty
        else:
            mesh = trimesh.util.concatenate(base_meshes)
        
    except Exception as e:
        raise RuntimeError(f"Failed to extrude base geometry. Error: {e}")

    # 4. Backing Layer
    if backing_thickness > 0:
        try:
            # Logic: Create a SOLID silhouette (Filling all internal holes like triangles)
            # But we must PRESERVE (Re-cut) the Earring Loop Hole.
            
            # 1. Create Filled Solid from the Silhouette (which might have holes currently)
            # We use only the Exterior rings.
            current_geoms = []
            if isinstance(backing_silhouette, MultiPolygon):
                current_geoms = list(backing_silhouette.geoms)
            else:
                current_geoms = [backing_silhouette]
            
            filled_geoms = []
            for g in current_geoms:
                if g.is_valid and g.area > 1e-4:
                    filled_geoms.append(Polygon(g.exterior))
            
            # This is now a solid block with NO holes
            backing_solid = unary_union(filled_geoms)
            
            # 2. Re-cut the Earring Loop Hole
            # We must cut it again because 'filled_geoms' filled it up!
            if add_loop and final_positions:
                 # Calculate the hole shapes
                 hole_shapes = []
                 hole_radius = loop_size_mm / 2
                 for (px, py) in final_positions:
                     msg_p = Point(px, py)
                     # We always cut the hole for the loop mechanism
                     hole_shapes.append(msg_p.buffer(hole_radius, resolution=32))
                 
                 if hole_shapes:
                     all_holes = unary_union(hole_shapes)
                     backing_solid = backing_solid.difference(all_holes)

            # 3. Extrude
            if backing_solid.is_valid and backing_solid.area > 1e-4:
                b_geoms = []
                if isinstance(backing_solid, MultiPolygon):
                    b_geoms = list(backing_solid.geoms)
                else:
                    b_geoms = [backing_solid]
                
                b_meshes = []
                for bg in b_geoms:
                    if bg.area > 1e-4:
                        bm = trimesh.creation.extrude_polygon(bg, height=backing_thickness)
                        b_meshes.append(bm)
                
                if b_meshes:
                    backing_mesh = trimesh.util.concatenate(b_meshes)
                    # Merge with Base Mesh
                    if isinstance(mesh, trimesh.Trimesh) and len(mesh.vertices) > 0:
                        mesh = trimesh.util.concatenate([mesh, backing_mesh])
                    else:
                        mesh = backing_mesh

        except Exception as e:
            print(f"Warning: Failed to generate backing layer: {e}")

    # 4. Extrude Details
    if detail_lines and detail_thickness > 0:
        try:
            detail_meshes = []
            line_width = 0.8 # Fixed printable width for lines
            
            for line in detail_lines:
                # Buffer the line to create a polygon (2D)
                # Cap style 1 = Round, 2 = Flat/Square
                buffered_line = line.buffer(line_width / 2, cap_style=1, resolution=16)
                
                # Check for intersection with base? 
                # Actually, usually details are ON TOP of the base or Cut INTO it.
                # User asked for "extrude by a slider". Assuming ADDITIVE (embossing).
                # If using difference, that would be engraving.
                # Given "cookie cutter" context, lines usually mean "Imprint" (blades inside) 
                # that are shorter than the outline (cutting edge).
                # Wait, "Earring Generator".
                # For earrings, "lines" usually mean "Raised Pattern".
                # So we extrude them to `detail_thickness`.
                # If thickness matches base, it's just part of the shape.
                # Usually raised pattern is on top? Or same height?
                
                # Let's assume height = detail_thickness.
                # If these are separate parts, we just union them.
                
                if buffered_line.is_valid and buffered_line.area > 0:
                     # Calculate Extrusion Height
                     # We want details to sit ON TOP of the highest surface (Base or Backing).
                     # To ensure they are visible and supported, we extrude them as pillars from Z=0 
                     # to (MaxSurfaceHeight + DetailThickness).
                     # Since TRimesh union handles overlap, this is safe.
                     
                     base_h = thickness if (shapely_geom and shapely_geom.area > 0) else 0.0
                     max_h = max(base_h, backing_thickness)
                     total_h = max_h + detail_thickness
                     
                     dm = trimesh.creation.extrude_polygon(buffered_line, height=total_h)
                     detail_meshes.append(dm)
            
            if detail_meshes:
                details_combined = trimesh.util.concatenate(detail_meshes)
                mesh = trimesh.util.concatenate([mesh, details_combined])
                
        except Exception as e:
            print(f"Warning: Failed to extrude detail lines: {e}")

    return mesh

def attach_loop(mesh, loop_diameter_mm, thickness, manual_x=None, manual_y=None):
    """
    Attaches a torus/ring to the top-center of the mesh, or at manual_x/y if provided.
    """
    # Find bounding box
    bounds = mesh.bounds
    # bounds is [[min_x, min_y, min_z], [max_x, max_y, max_z]]
    
    min_x, min_y, _ = bounds[0]
    max_x, max_y, max_z = bounds[1]
    
    center_x = (min_x + max_x) / 2
    top_y = max_y
    
    # Parameters for the loop
    outer_radius = loop_diameter_mm / 2
    inner_radius = outer_radius * 0.6 # The hole is 60% of the loop
    
    # Determine placement
    if manual_x is not None and manual_y is not None:
        place_x = manual_x
        # For manual placement, the user clicked where the CENTER of the loop should be
        # We don't need all the overlap calculation logic for auto-placement
        # But we might need Z correction (center Z = thickness/2 usually?)
        # extrude_polygon creates base at Z=0. Loop created at Z=0.
        # They align in Z automatically.
        place_y = manual_y
    else:
        # Auto placement: Top Center
        # Overlap slightly for connection
        overlap = outer_radius * 0.3
        place_x = center_x
        place_y = top_y - overlap + outer_radius
    
    # Create the loop shape (2D annulus)
    # We'll extrude a circle with a hole
    ring_res = 32
    
    # Create the 2D doughnut
    from shapely.geometry import Point
    loop_center = Point(center_x, top_y + outer_radius - (outer_radius * 0.2)) # Overlap slightly
    
    # Actually, let's just make a 3D torus or tube? 
    # Simpler: Extrude an annulus.
    
    # Construct annulus relative to (0,0) then move it
    loop_poly = Point(0,0).buffer(outer_radius, resolution=ring_res).difference(
        Point(0,0).buffer(inner_radius, resolution=ring_res)
    )
    
    loop_mesh = trimesh.creation.extrude_polygon(loop_poly, height=thickness)
    
    # Move loop to position
    # The loop was created at 0,0. We need to move it to (center_x, top_y + offset)
    # Overlap: we want the loop to structurally connect. Sinking it in by ~1-2mm or a fraction of radius.
    overlap = outer_radius * 0.3
    target_y = top_y - overlap + outer_radius 
    # Wait, top_y is the highest point of the earring.
    # We want the loop CENTER to be at top_y + outer_radius - overlap?
    # Let's say we want the loop to stick OUT.
    # New Center Y = top_y + inner_radius. That puts the bottom of the "hole" roughly at top_y (ignoring thickness of ring).
    
    offset_transform = trimesh.transformations.translation_matrix(
        [place_x, place_y, 0]
    )
    loop_mesh.apply_transform(offset_transform)
    
    # Combine meshes
    combined = trimesh.util.concatenate([mesh, loop_mesh])
    
    # Optional: cleanup (boolean union to actually merge geometry) is cleaner but slower.
    # Concatenate is usually fine for slicers as long as they overlap.
    # However, trimesh.boolean.union is better if installed (requires blender or manifold software usually).
    # We will stick to concatenation for speed/compatibility. Slicers (Cura/PrusaSlicer) handle overlapping meshes fine.
    
    return combined

def export_stl(mesh, output_path):
    mesh.export(output_path)
