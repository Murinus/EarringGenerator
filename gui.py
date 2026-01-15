import customtkinter as ctk
from tkinter import filedialog, Canvas
import os
import threading
from converter import load_svg, process_geometry, export_stl
from shapely.geometry import Polygon, MultiPolygon
from shapely.affinity import scale as scale_geom

ctk.set_appearance_mode("Dark")
ctk.set_default_color_theme("blue")

class EarringGeneratorApp(ctk.CTk):
    def __init__(self):
        super().__init__()

        self.title("Earring Generator")
        self.geometry("900x600")

        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)

        # -- Sidebar (Controls) --
        self.sidebar_frame = ctk.CTkFrame(self, width=250, corner_radius=0)
        self.sidebar_frame.grid(row=0, column=0, sticky="nsew")
        self.sidebar_frame.grid_rowconfigure(8, weight=1)

        self.logo_label = ctk.CTkLabel(self.sidebar_frame, text="EarringGen v13", font=ctk.CTkFont(size=20, weight="bold"))
        self.logo_label.grid(row=0, column=0, padx=20, pady=(20, 10))

        # Upload Button
        self.upload_btn = ctk.CTkButton(self.sidebar_frame, text="Load SVG", command=self.load_file)
        self.upload_btn.grid(row=1, column=0, padx=20, pady=10)

        # Settings
        self.settings_label = ctk.CTkLabel(self.sidebar_frame, text="Settings:", anchor="w")
        self.settings_label.grid(row=2, column=0, padx=20, pady=(10, 0), sticky="w")

        # Thickness
        self.thickness_label = ctk.CTkLabel(self.sidebar_frame, text="Thickness (mm):")
        self.thickness_label.grid(row=3, column=0, padx=20, pady=(10, 0), sticky="w")
        
        # Value Label for Thickness
        self.thickness_value_label = ctk.CTkLabel(self.sidebar_frame, text="2.0")
        self.thickness_value_label.grid(row=3, column=0, padx=20, pady=(10, 0), sticky="e")

        self.thickness_var = ctk.DoubleVar(value=2.0)
        self.thickness_slider = ctk.CTkSlider(self.sidebar_frame, from_=0.5, to=10.0, variable=self.thickness_var, command=self.update_thickness_label)
        self.thickness_slider.grid(row=4, column=0, padx=20, pady=(0, 10))
        
        # Scale (Target Size)
        self.scale_label = ctk.CTkLabel(self.sidebar_frame, text="Target Max Size (mm):")
        self.scale_label.grid(row=5, column=0, padx=20, pady=(10,0), sticky="w")
        self.scale_var = ctk.DoubleVar(value=50.0) # Default 50mm
        self.scale_entry = ctk.CTkEntry(self.sidebar_frame, textvariable=self.scale_var)
        self.scale_entry.grid(row=6, column=0, padx=20, pady=(0, 10))

        # Loop Toggle
        self.loop_var = ctk.BooleanVar(value=True)
        self.loop_switch = ctk.CTkSwitch(self.sidebar_frame, text="Add Earring Loop", variable=self.loop_var)
        self.loop_switch.grid(row=7, column=0, padx=20, pady=(10, 0))

        # Hole Size Slider
        self.hole_size_label = ctk.CTkLabel(self.sidebar_frame, text="Hole Diameter (mm):")
        self.hole_size_label.grid(row=8, column=0, padx=20, pady=(5, 0), sticky="w")
        self.hole_size_value_label = ctk.CTkLabel(self.sidebar_frame, text="2.0")
        self.hole_size_value_label.grid(row=8, column=0, padx=20, pady=(5, 0), sticky="e")
        
        self.hole_size_var = ctk.DoubleVar(value=2.0)
        self.hole_size_slider = ctk.CTkSlider(self.sidebar_frame, from_=1.0, to=6.0, variable=self.hole_size_var, command=self.update_holesize_label)
        self.hole_size_slider.grid(row=9, column=0, padx=20, pady=(0, 10))

        # Detail/Line Imprint Height
        self.detail_thick_label = ctk.CTkLabel(self.sidebar_frame, text="Detail Height (mm):")
        self.detail_thick_label.grid(row=10, column=0, padx=20, pady=(5, 0), sticky="w")
        self.detail_thick_value = ctk.CTkLabel(self.sidebar_frame, text="0.8")
        self.detail_thick_value.grid(row=10, column=0, padx=20, pady=(5, 0), sticky="e")
        
        self.detail_thick_var = ctk.DoubleVar(value=0.8)
        self.detail_thick_slider = ctk.CTkSlider(self.sidebar_frame, from_=0.0, to=5.0, variable=self.detail_thick_var, command=self.update_detail_thick_label)
        self.detail_thick_slider.grid(row=11, column=0, padx=20, pady=(0, 10))

        # Backing Thickness (Silhouette)
        self.backing_thick_label = ctk.CTkLabel(self.sidebar_frame, text="Backing Height (mm):")
        self.backing_thick_label.grid(row=12, column=0, padx=20, pady=(5, 0), sticky="w")
        self.backing_thick_value = ctk.CTkLabel(self.sidebar_frame, text="0.0")
        self.backing_thick_value.grid(row=12, column=0, padx=20, pady=(5, 0), sticky="e")
        
        self.backing_thick_var = ctk.DoubleVar(value=0.0)
        self.backing_thick_slider = ctk.CTkSlider(self.sidebar_frame, from_=0.0, to=5.0, variable=self.backing_thick_var, command=self.update_backing_thick_label)
        self.backing_thick_slider.grid(row=13, column=0, padx=20, pady=(0, 10))

        # Manual Loop Placement Toggle
        self.manual_loop_var = ctk.BooleanVar(value=False)
        self.manual_loop_switch = ctk.CTkSwitch(self.sidebar_frame, text="Manual Placement", variable=self.manual_loop_var, command=self.frame_update)
        self.manual_loop_switch.grid(row=14, column=0, padx=20, pady=0)

        # Cookie Cutter Mode
        self.cookie_mode_var = ctk.BooleanVar(value=False)
        self.cookie_switch = ctk.CTkSwitch(self.sidebar_frame, text="Cookie Cutter Mode", variable=self.cookie_mode_var, command=self.frame_update)
        self.cookie_switch.grid(row=15, column=0, padx=20, pady=(10, 0))

        # Wall Thickness (Cookie Cutter)
        self.wall_thick_label = ctk.CTkLabel(self.sidebar_frame, text="Cutter Wall (mm):")
        self.wall_thick_label.grid(row=16, column=0, padx=20, pady=(5, 0), sticky="w")
        self.wall_thick_value = ctk.CTkLabel(self.sidebar_frame, text="1.0")
        self.wall_thick_value.grid(row=16, column=0, padx=20, pady=(5, 0), sticky="e")
        
        self.wall_thick_var = ctk.DoubleVar(value=1.0)
        self.wall_thick_slider = ctk.CTkSlider(self.sidebar_frame, from_=0.0, to=2.0, variable=self.wall_thick_var, command=self.update_wall_thick_label)
        self.wall_thick_slider.grid(row=17, column=0, padx=20, pady=(0, 10))

        # Lip Width (Cookie Cutter)
        self.lip_width_label = ctk.CTkLabel(self.sidebar_frame, text="Lip Width (mm):")
        self.lip_width_label.grid(row=18, column=0, padx=20, pady=(5, 0), sticky="w")
        self.lip_width_value = ctk.CTkLabel(self.sidebar_frame, text="1.5")
        self.lip_width_value.grid(row=18, column=0, padx=20, pady=(5, 0), sticky="e")
        
        self.lip_width_var = ctk.DoubleVar(value=1.5)
        self.lip_width_slider = ctk.CTkSlider(self.sidebar_frame, from_=0.0, to=5.0, variable=self.lip_width_var, command=self.update_lip_width_label)
        self.lip_width_slider.grid(row=19, column=0, padx=20, pady=(0, 10))

        # Preview 3D Button
        self.preview_btn = ctk.CTkButton(self.sidebar_frame, text="Preview 3D", command=self.preview_3d, state="disabled", fg_color="gray")
        self.preview_btn.grid(row=20, column=0, padx=20, pady=(20, 0))

        # Generate Button
        self.generate_btn = ctk.CTkButton(self.sidebar_frame, text="Generate STL", command=self.generate_stl, state="disabled", fg_color="green")
        self.generate_btn.grid(row=21, column=0, padx=20, pady=20)


        # -- Main Area (Preview) --
        self.preview_frame = ctk.CTkFrame(self)
        self.preview_frame.grid(row=0, column=1, padx=20, pady=20, sticky="nsew")
        
        # Canvas for drawing SVG Preview
        self.canvas = Canvas(self.preview_frame, bg="#2b2b2b", highlightthickness=0)
        self.canvas.pack(fill="both", expand=True, padx=10, pady=10)
        
        # Bind click event for manual placement
        self.canvas.bind("<Button-1>", self.on_canvas_click)
        self.canvas.bind("<B1-Motion>", self.on_canvas_drag)
        self.canvas.bind("<ButtonRelease-1>", self.on_canvas_release)
        self.canvas.bind("<Button-3>", self.on_right_click) # Right click to clear
        
        self.status_label = ctk.CTkLabel(self.preview_frame, text="Please load an SVG file.", anchor="w")
        self.status_label.pack(side="bottom", fill="x", padx=10, pady=10)

        self.current_poly = None
        self.current_lines = [] # List of LineString/MultiLineString
        self.input_path = None
        self.manual_loop_positions = [] # Stores list of (x, y) in Model Space
        self.dragging_idx = -1 # Index of the hole currently being dragged
        
        # Initial Frame Update
        self.frame_update()

    def update_thickness_label(self, value):
        self.thickness_value_label.configure(text=f"{float(value):.1f}")
    
    def frame_update(self):
        # Update Labels based on Mode
        if self.cookie_mode_var.get():
            self.backing_thick_label.configure(text="Lip Height (mm):")
        else:
            self.backing_thick_label.configure(text="Backing Height (mm):")
        
        self.draw_preview()

    def load_file(self):
        file_path = filedialog.askopenfilename(filetypes=[("SVG Files", "*.svg")])
        if file_path:
            self.input_path = file_path
            self.status_label.configure(text=f"Loading: {os.path.basename(file_path)}...")
            self.update_idletasks()
            self.manual_loop_positions = [] # Reset manual placement on new file
            self.dragging_idx = -1
            self.current_lines = []
            
            try:
                self.current_poly, self.current_lines, stats = load_svg(file_path)
                self.draw_preview()
                stats_str = f"Polys: {stats['polygons']}, Lines: {stats['lines']}"
                self.status_label.configure(text=f"Loaded: {os.path.basename(file_path)} [{stats_str}]")
                self.generate_btn.configure(state="normal")
                self.preview_btn.configure(state="normal", fg_color="#1f538d")
            except Exception as e:
                self.status_label.configure(text=f"Error loading SVG: {e}")

    def get_transform_params(self):
        """Calculates scale and offset for mapping Model <-> Screen."""
        if self.current_poly is None and not self.current_lines:
            return None

        cw = self.canvas.winfo_width()
        ch = self.canvas.winfo_height()
        if cw < 50: cw = 600
        if ch < 50: ch = 500

        # Calculate combined bounds
        minx, miny, maxx, maxy = 0, 0, 0, 0
        initialized = False
        
        if self.current_poly:
             minx, miny, maxx, maxy = self.current_poly.bounds
             initialized = True
             
        if self.current_lines:
            for line in self.current_lines:
                lminx, lminy, lmaxx, lmaxy = line.bounds
                if not initialized:
                    minx, miny, maxx, maxy = lminx, lminy, lmaxx, lmaxy
                    initialized = True
                else:
                    minx = min(minx, lminx)
                    miny = min(miny, lminy)
                    maxx = max(maxx, lmaxx)
                    maxy = max(maxy, lmaxy)
        
        if not initialized: return None

        w = maxx - minx
        h = maxy - miny
        if w == 0 and h == 0: return None # Single point

        padding = 50
        scale_x = (cw - padding * 2) / w
        scale_y = (ch - padding * 2) / h
        scale_factor = min(scale_x, scale_y)
        
        cx = (minx + maxx) / 2
        cy = (miny + maxy) / 2
        
        return {
            "scale": scale_factor,
            "cx": cx, "cy": cy,
            "cw": cw, "ch": ch
        }

    def model_to_screen(self, x, y, params):
        if not params: return 0, 0
        nx = (x - params["cx"]) * params["scale"] + (params["cw"] / 2)
        ny = (params["cy"] - y) * params["scale"] + (params["ch"] / 2)
        return nx, ny

    def screen_to_model(self, x, y, params):
        if not params: return 0, 0
        mx = (x - (params["cw"] / 2)) / params["scale"] + params["cx"]
        my = params["cy"] - (y - (params["ch"] / 2)) / params["scale"]
        return mx, my

    def on_right_click(self, event):
        if self.manual_loop_positions:
            self.manual_loop_positions.pop() # Remove last
            self.draw_preview()
            self.status_label.configure(text=f"Removed last hole. Total: {len(self.manual_loop_positions)}")
        else:
            self.status_label.configure(text="No manual holes to remove.")

    def on_canvas_drag(self, event):
        if self.dragging_idx == -1: return
        
        params = self.get_transform_params()
        if not params: return
        
        mx, my = self.screen_to_model(event.x, event.y, params)
        
        # Update position
        self.manual_loop_positions[self.dragging_idx] = (mx, my)
        self.draw_preview()
        self.status_label.configure(text=f"Dragging Hole {self.dragging_idx+1} to ({mx:.1f}, {my:.1f})")

    def on_canvas_release(self, event):
        if self.dragging_idx != -1:
             self.dragging_idx = -1
             self.status_label.configure(text="Hole placed.")
             self.draw_preview() # Redraw to clear highlight color

    def on_canvas_click(self, event):
        # Renaming functionality to 'Left Down' effectively
        if not self.manual_loop_var.get() or self.current_poly is None:
            return
            
        params = self.get_transform_params()
        if not params: return
        
        mx, my = self.screen_to_model(event.x, event.y, params)
        
        # HIT TEST: Check if clicking near an existing hole to drag
        hit_radius_px = 15 # pixels
        hit_dist_model = hit_radius_px / params["scale"] # Convert px radius to model units
        
        clicked_hole_idx = -1
        import math
        for idx, (hx, hy) in enumerate(self.manual_loop_positions):
            dist = math.sqrt((mx - hx)**2 + (my - hy)**2)
            if dist < hit_dist_model:
                clicked_hole_idx = idx
                break
        
        if clicked_hole_idx != -1:
            # Start Dragging
            self.dragging_idx = clicked_hole_idx
            self.status_label.configure(text=f"Dragging Hole {clicked_hole_idx+1}...")
        else:
            # Add New Hole if not dragging and limit not reached
            if len(self.manual_loop_positions) >= 4:
                self.status_label.configure(text="Max 4 manual holes allowed. Right-click to remove.")
                return

            self.manual_loop_positions.append((mx, my))
            self.draw_preview()
            self.status_label.configure(text=f"Hole {len(self.manual_loop_positions)} placed at: ({mx:.1f}, {my:.1f})")

    def update_detail_thick_label(self, value):
        self.detail_thick_value.configure(text=f"{float(value):.1f}")

    def draw_preview(self):
        self.canvas.delete("all")
        if self.current_poly is None:
            return

        params = self.get_transform_params()
        if not params: return

        # Helper to transform points using closures
        def transform(x, y):
            return self.model_to_screen(x, y, params)

        geoms = [self.current_poly]
        if isinstance(self.current_poly, MultiPolygon):
            geoms = self.current_poly.geoms

        for poly in geoms:
            # Draw exterior
            pts = list(poly.exterior.coords)
            t_pts = [transform(x, y) for x, y in pts]
            # Flatten list for create_polygon
            flat_pts = [coord for pt in t_pts for coord in pt]
            self.canvas.create_polygon(flat_pts, outline="#3B8ED0", fill="#1f538d", width=2)

            # Draw interiors (holes)
            for interior in poly.interiors:
                pts = list(interior.coords)
                t_pts = [transform(x, y) for x, y in pts]
                flat_pts = [coord for pt in t_pts for coord in pt]
                # Draw holes in background color to simulate hole
                self.canvas.create_polygon(flat_pts, outline="#3B8ED0", fill="#2b2b2b", width=2)
        
        # Draw Detail Lines (Yellow)
        if self.current_lines:
             for line in self.current_lines:
                 # LineString or MultiLineString
                 sub_lines = [line]
                 if hasattr(line, 'geoms'):
                     sub_lines = list(line.geoms)
                 
                 for l in sub_lines:
                     pts = list(l.coords)
                     t_pts = [transform(x, y) for x, y in pts]
                     flat_pts = [coord for pt in t_pts for coord in pt]
                     # Draw line
                     self.canvas.create_line(flat_pts, fill="yellow", width=1)

        # Draw Loop Indicator if Manual Placement is On
        if self.manual_loop_var.get():
             # Draw instruction text
             self.canvas.create_text(params["cw"]/2, 20, text="Click to place, Drag to move", fill="white")
             
        if self.manual_loop_positions:
            for idx, pos in enumerate(self.manual_loop_positions):
                lx, ly = transform(*pos)
                r = 6 
                # Color code
                color = "red"
                if idx == self.dragging_idx: color = "yellow"
                self.canvas.create_oval(lx-r, ly-r, lx+r, ly+r, fill=color, outline="white")
                self.canvas.create_text(lx, ly-12, text=str(idx+1), fill="white", font=("Arial", 9, "bold"))

    def update_holesize_label(self, value):
        self.hole_size_value_label.configure(text=f"{float(value):.1f}")
        
    def update_backing_thick_label(self, value):
        self.backing_thick_value.configure(text=f"{float(value):.1f}")
        
    def update_wall_thick_label(self, value):
        self.wall_thick_value.configure(text=f"{float(value):.1f}")
        
    def update_lip_width_label(self, value):
        self.lip_width_value.configure(text=f"{float(value):.1f}")
        
    def get_settings(self):
        # We now return a list of positions if manual mode is on
        loop_positions = []
        if self.manual_loop_var.get() and self.manual_loop_positions:
            loop_positions = self.manual_loop_positions
            
        return {
            "thickness": self.thickness_var.get(),
            "target_size_mm": self.scale_var.get(),
            "add_loop": self.loop_var.get(),
            "loop_size_mm": self.hole_size_var.get(),
            "loop_positions": loop_positions,
            "detail_lines": self.current_lines,
            "detail_thickness": self.detail_thick_var.get(),
            "backing_thickness": self.backing_thick_var.get(),
            "cookie_mode": self.cookie_mode_var.get(),
            "wall_thickness": self.wall_thick_var.get(),
            "lip_width": self.lip_width_var.get()
        }
    
    def preview_3d(self):
        if not self.current_poly: return
        
        self.status_label.configure(text="Generating 3D Preview...")
        self.update_idletasks()
        
        def run_preview():
            try:
                settings = self.get_settings()
                mesh = process_geometry(self.current_poly, **settings)
                
                # HTML Preview Strategy:
                # 1. Export mesh to GLB (Standard for web)
                # 2. Creating a temporary HTML file using <model-viewer>
                # 3. Open in browser
                
                import tempfile
                import webbrowser
                import base64
                
                # Create a temporary file for the HTML
                # We embed the GLB as base64 so it's a single file we can open easily
                # without strict CORs issues if the browser treats local files strictly.
                
                glb_data = mesh.export(file_type='glb')
                b64_glb = base64.b64encode(glb_data).decode('utf-8')
                
                html_content = f"""
                <!DOCTYPE html>
                <html>
                <head>
                    <title>Earring Preview</title>
                    <style>
                        body {{ margin: 0; background-color: #2b2b2b; color: white; font-family: sans-serif; }}
                        model-viewer {{ width: 100vw; height: 100vh; }}
                        .controls {{ position: absolute; top: 10px; left: 10px; z-index: 100; background: rgba(0,0,0,0.6); padding: 15px; border-radius: 8px; backdrop-filter: blur(5px); }}
                        .control-group {{ margin-bottom: 10px; }}
                        label {{ display: block; margin-bottom: 5px; font-size: 0.9em; }}
                        select {{ background: #444; color: white; border: 1px solid #666; padding: 5px; border-radius: 4px; width: 100%; }}
                    </style>
                    <script type="module" src="https://ajax.googleapis.com/ajax/libs/model-viewer/3.4.0/model-viewer.min.js"></script>
                </head>
                <body>
                    <div class="controls">
                        <h3 style="margin-top: 0">3D Preview (Color Controls)</h3>
                        <p style="font-size: 0.8em; color: #ccc;">Left Click: Rotate | Scroll: Zoom | Right Click: Pan</p>
                        
                        <div class="control-group">
                            <label for="bgColor">Background Key</label>
                            <select id="bgColor">
                                <option value="#2b2b2b">Dark Grey</option>
                                <option value="#000000" selected>Black</option>
                                <option value="#ffffff">White</option>
                                <option value="#000080">Navy Blue</option>
                            </select>
                        </div>

                        <div class="control-group">
                            <label for="modelColor">STL Color</label>
                            <select id="modelColor">
                                <option value="default">Default (White/Grey)</option>
                                <option value="#007bff" selected>Blue</option>
                                <option value="#ff0000">Red</option>
                                <option value="#800080">Purple</option>
                                <option value="#28a745">Green</option>
                                <option value="#ffff00">Yellow</option>
                                <option value="#ffffff">White</option>
                                <option value="#fd7e14">Orange</option>
                            </select>
                        </div>
                    </div>

                    <model-viewer 
                        id="viewer"
                        src="data:model/gltf-binary;base64,{b64_glb}" 
                        camera-controls 
                        auto-rotate
                        shadow-intensity="1"
                        style="background-color: #000000;"
                    ></model-viewer>

                    <script>
                        const viewer = document.querySelector('#viewer');
                        const bgSelect = document.querySelector('#bgColor');
                        const modelSelect = document.querySelector('#modelColor');

                        // Apply default model color on load
                        viewer.addEventListener('load', () => {{
                            const color = modelSelect.value;
                            if(color !== 'default') {{
                                const material = viewer.model.materials[0];
                                // Parse hex to RGBA
                                const r = parseInt(color.slice(1, 3), 16) / 255;
                                const g = parseInt(color.slice(3, 5), 16) / 255;
                                const b = parseInt(color.slice(5, 7), 16) / 255;
                                material.pbrMetallicRoughness.setBaseColorFactor([r, g, b, 1.0]);
                            }}
                        }});

                        bgSelect.addEventListener('change', (event) => {{
                            viewer.style.backgroundColor = event.target.value;
                            // Adjust text color for contrast if needed
                            if(event.target.value === '#ffffff') {{
                                document.body.style.color = 'black';
                                document.querySelector('.controls').style.color = 'white'; // Keep panel dark
                            }}
                        }});

                        modelSelect.addEventListener('change', (event) => {{
                            const color = event.target.value;
                            if(!viewer.model) return;
                            
                            const material = viewer.model.materials[0];
                            
                            if (color === 'default') {{
                                // Reset to roughly original white/grey
                                material.pbrMetallicRoughness.setBaseColorFactor([1, 1, 1, 1]);
                            }} else {{
                                // Convert hex to rgba array
                                const hex = color.replace('#', '');
                                const r = parseInt(hex.substring(0, 2), 16) / 255;
                                const g = parseInt(hex.substring(2, 4), 16) / 255;
                                const b = parseInt(hex.substring(4, 6), 16) / 255;
                                material.pbrMetallicRoughness.setBaseColorFactor([r, g, b, 1.0]);
                            }}
                        }});
                    </script>
                </body>
                </html>
                """
                
                fd, path = tempfile.mkstemp(suffix=".html")
                with os.fdopen(fd, 'w') as tmp:
                    tmp.write(html_content)
                
                webbrowser.open(f'file://{path}')
                
                self.status_label.configure(text="Preview opened in browser.")
            except Exception as e:
                self.status_label.configure(text=f"Preview Error: {e}")

        # Run in thread so UI doesn't freeze
        import threading
        threading.Thread(target=run_preview).start()

    def generate_stl(self):
        if not self.input_path or not self.current_poly:
            return

        try:
            settings = self.get_settings()
            
            output_file = filedialog.asksaveasfilename(defaultextension=".stl", filetypes=[("STL Files", "*.stl")])
            if not output_file:
                return

            self.status_label.configure(text="Generating STL... Please wait.")
            self.update_idletasks()

            # Run in thread to not freeze UI
            def run():
                try:
                    mesh = process_geometry(self.current_poly, **settings)
                    export_stl(mesh, output_file)
                    self.status_label.configure(text=f"Saved to: {output_file}")
                except Exception as e:
                    self.status_label.configure(text=f"Error generating STL: {e}")

            threading.Thread(target=run).start()

        except Exception as e:
            self.status_label.configure(text=f"Error starting generation: {e}")

if __name__ == "__main__":
    app = EarringGeneratorApp()
    app.mainloop()
