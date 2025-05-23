"""
Coordinate Finder Tool

Click on the template image to get exact pixel coordinates.
Works independently of screen size/zoom.

Usage:
    python scripts/find_coordinates.py

Instructions:
    1. Left-click to mark a point and print coordinates
    2. Right-click to mark the second corner of a box (prints box dimensions)
    3. Press 'Q' to quit
    4. Press 'R' to reset/clear marks
"""

import tkinter as tk
from PIL import Image, ImageTk
from pathlib import Path


class CoordinateFinder:
    def __init__(self, image_path: str):
        self.image_path = Path(image_path)
        self.root = tk.Tk()
        self.root.title(f"Coordinate Finder - {self.image_path.name}")
        
        # Load image
        self.pil_image = Image.open(self.image_path)
        self.img_width, self.img_height = self.pil_image.size
        
        print(f"\n{'='*60}")
        print(f"Image: {self.image_path.name}")
        print(f"Size: {self.img_width} x {self.img_height} pixels")
        print(f"{'='*60}")
        print("\nInstructions:")
        print("  LEFT-CLICK  = Mark point (prints X, Y)")
        print("  RIGHT-CLICK = Mark second corner (prints box dimensions)")
        print("  Q           = Quit")
        print("  R           = Reset marks")
        print(f"{'='*60}\n")
        
        # Scale image to fit screen if too large
        screen_width = self.root.winfo_screenwidth() - 100
        screen_height = self.root.winfo_screenheight() - 150
        
        self.scale = 1.0
        if self.img_width > screen_width or self.img_height > screen_height:
            scale_w = screen_width / self.img_width
            scale_h = screen_height / self.img_height
            self.scale = min(scale_w, scale_h)
            
            new_width = int(self.img_width * self.scale)
            new_height = int(self.img_height * self.scale)
            display_image = self.pil_image.resize((new_width, new_height), Image.LANCZOS)
            print(f"(Displayed at {self.scale:.1%} scale for screen fit)")
            print(f"(Actual coordinates will be calculated correctly)\n")
        else:
            display_image = self.pil_image
        
        self.tk_image = ImageTk.PhotoImage(display_image)
        
        # Create canvas
        self.canvas = tk.Canvas(
            self.root, 
            width=self.tk_image.width(), 
            height=self.tk_image.height()
        )
        self.canvas.pack()
        self.canvas.create_image(0, 0, anchor=tk.NW, image=self.tk_image)
        
        # State
        self.first_point = None
        self.marks = []
        
        # Bindings
        self.canvas.bind("<Button-1>", self.on_left_click)
        self.canvas.bind("<Button-3>", self.on_right_click)
        self.root.bind("<Key>", self.on_key)
        
        # Status label
        self.status = tk.Label(self.root, text="Left-click to mark points | Right-click for second corner | Q=Quit | R=Reset")
        self.status.pack()
        
    def get_real_coords(self, event):
        """Convert displayed coordinates to actual image coordinates."""
        real_x = int(event.x / self.scale)
        real_y = int(event.y / self.scale)
        return real_x, real_y
    
    def on_left_click(self, event):
        """Mark a point and store as first corner."""
        x, y = self.get_real_coords(event)
        self.first_point = (x, y)
        
        # Draw marker
        r = 5
        mark = self.canvas.create_oval(
            event.x - r, event.y - r, 
            event.x + r, event.y + r, 
            fill="red", outline="white"
        )
        self.marks.append(mark)
        
        print(f"Point: X={x}, Y={y}")
        self.status.config(text=f"First corner: ({x}, {y}) - Right-click for second corner")
    
    def on_right_click(self, event):
        """Mark second corner and calculate box dimensions."""
        if self.first_point is None:
            print("Left-click first to set the first corner!")
            return
        
        x2, y2 = self.get_real_coords(event)
        x1, y1 = self.first_point
        
        # Calculate box
        box_x = min(x1, x2)
        box_y = min(y1, y2)
        box_width = abs(x2 - x1)
        box_height = abs(y2 - y1)
        
        # Draw rectangle
        rect = self.canvas.create_rectangle(
            x1 * self.scale, y1 * self.scale,
            x2 * self.scale, y2 * self.scale,
            outline="lime", width=2
        )
        self.marks.append(rect)
        
        print(f"\n{'─'*40}")
        print(f"BOX COORDINATES:")
        print(f"  Top-Left:  X={box_x}, Y={box_y}")
        print(f"  Size:      {box_width} x {box_height}")
        print(f"\nPython dict format:")
        print(f'  "x": {box_x},')
        print(f'  "y": {box_y},')
        print(f'  "width": {box_width},')
        print(f'  "height": {box_height},')
        print(f"{'─'*40}\n")
        
        self.status.config(text=f"Box: ({box_x}, {box_y}) size {box_width}x{box_height}")
        self.first_point = None
    
    def on_key(self, event):
        """Handle keyboard input."""
        if event.char.lower() == 'q':
            print("\nQuitting...")
            self.root.quit()
        elif event.char.lower() == 'r':
            # Clear all marks
            for mark in self.marks:
                self.canvas.delete(mark)
            self.marks.clear()
            self.first_point = None
            self.status.config(text="Marks cleared. Left-click to start again.")
            print("Marks cleared.")
    
    def run(self):
        """Start the GUI."""
        self.root.mainloop()


if __name__ == "__main__":
    # Path to template
    template_path = Path(__file__).parent.parent / "app" / "public" / "greentemplate.png"
    
    if not template_path.exists():
        print(f"Template not found: {template_path}")
        exit(1)
    
    finder = CoordinateFinder(str(template_path))
    finder.run()
