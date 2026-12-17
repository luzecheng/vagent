"""Simultaneous insert. Rephotograph the same animation using the second lens."""
from pathlib import Path
import sys,runpy
import bpy
from mathutils import Vector as V

args=sys.argv[sys.argv.index("--")+1:]
sc=bpy.context.scene
lens=bpy.data.cameras.new("Pneumatic release · 47 mm")
cam=bpy.data.objects.new("Over Pip's shoulder",lens)
sc.collection.objects.link(cam)
aim=V((-.333,-.349,.262))
cam.location=aim+V((.29,-1,.49)).normalized()*1.16
cam.rotation_euler=(aim-cam.location).to_track_quat('-Z','Y').to_euler()
lens.lens=47
lens.dof.use_dof=True
lens.dof.focus_distance=1.16
lens.dof.aperture_fstop=6
lens.dof.aperture_blades=8
sc.camera=cam
runpy.run_path(str(Path(__file__).resolve().parents[1]/"cinema_ep2/play.py"),run_name="__main__")

