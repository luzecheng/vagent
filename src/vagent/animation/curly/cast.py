"""Jointed 3D cast for Curly’s Photo Studio, with IK and sculpted feather controls."""

from __future__ import annotations

import math
from math import acos, atan2, cos, pi, sin, sqrt
import bpy as b
from mathutils import Euler, Matrix, Vector as V

from feather import Feather
from kit import (
    TAU,
    clamp,
    lerp,
    make_box,
    make_capsule,
    make_cylinder,
    make_eyelid_shell,
    make_loft,
    make_obj,
    make_pbr_mat,
    make_sphere,
    make_stylized_coat_mat,
    make_tube_along_points,
)


def _aim_eyeball(eye_pivot, world_target: V, max_yaw: float = 0.37, max_pitch: float = 0.35):
    """Rotate eye_pivot (whose local -Y is straight forward) toward world_target within natural limits."""
    b.context.view_layer.update()
    parent_inv = eye_pivot.parent.matrix_world.inverted()
    local_target = parent_inv @ world_target
    d = local_target - eye_pivot.location
    if d.length < 1e-5:
        return
    d.normalize()
    # Local forward is -Y, right is +X, up is +Z
    yaw = clamp(atan2(d.x, max(0.15, -d.y)), -max_yaw, max_yaw)
    horiz = sqrt(d.x * d.x + d.y * d.y)
    pitch = clamp(atan2(d.z, max(0.15, horiz)), -max_pitch, max_pitch)
    # The optical axis points down -Y, hence negative X rotation looks up.
    eye_pivot.rotation_euler = (-pitch, 0.0, yaw)


def _solve_2bone_ik(
    shoulder_w: V,
    target_w: V,
    l1: float,
    l2: float,
    pole_hint_w: V,
) -> tuple[V, V]:
    """Return world-space (elbow_pos, hand_pos) for a 2-link arm."""
    diff = target_w - shoulder_w
    dist = diff.length
    max_reach = (l1 + l2) * 0.992
    min_reach = abs(l1 - l2) + 0.015
    if dist < 1e-5:
        diff = V((0.0, -1.0, 0.0))
        dist = min_reach
    d_clamped = clamp(dist, min_reach, max_reach)
    axis = diff.normalized()
    hand_pos = shoulder_w + axis * d_clamped

    # Law of cosines for elbow offset
    cos_a = clamp((l1 * l1 + d_clamped * d_clamped - l2 * l2) / (2.0 * l1 * d_clamped), -1.0, 1.0)
    a_dist = l1 * cos_a
    h_dist = sqrt(max(0.0, l1 * l1 - a_dist * a_dist))

    # Build bend direction orthogonal to axis toward pole_hint_w
    to_pole = pole_hint_w - shoulder_w
    bend_dir = to_pole - axis * to_pole.dot(axis)
    if bend_dir.length < 1e-5:
        bend_dir = V((0.0, 0.0, -1.0))
    else:
        bend_dir.normalize()

    elbow_pos = shoulder_w + axis * a_dist + bend_dir * h_dist
    return elbow_pos, hand_pos


class CurlySquirrel:
    """Curly (松鼠卷卷) — perfectionist stylized 3D squirrel photographer."""

    def __init__(self, loc=(-0.155, 0.03, 0.0), yaw: float = 0.28):
        self.base_loc = V(loc)
        self.base_yaw = yaw
        self.root = make_obj("Curly_Root", None, None, loc=loc, rot=(0.0, 0.0, yaw))

        # Chestnut felt and contrasting cream accents.
        self.m_fur = make_stylized_coat_mat(
            "Curly_Fur_Chestnut", "BC4B1B", "ED8543", rough=0.49, sheen=0.34, sss=0.14, bump_scale=95.0, bump_strength=0.022
        )
        self.m_fur_dark = make_stylized_coat_mat(
            "Curly_Fur_Espresso", "4B2410", "7D4222", rough=0.45, sheen=0.28, sss=0.08, bump_scale=110.0, bump_strength=0.02
        )
        self.m_cream = make_stylized_coat_mat(
            "Curly_Fur_Cream", "F3D9B5", "FFF3DF", rough=0.52, sheen=0.32, sss=0.18, bump_scale=95.0, bump_strength=0.018
        )
        self.m_ear_in = make_stylized_coat_mat(
            "Curly_Ear_Peach", "E8A789", "FFD3BE", rough=0.48, sheen=0.2, sss=0.26, bump_strength=0.01
        )
        self.m_nose = make_pbr_mat("Curly_Nose", "36180B", rough=0.17, coat=0.78, coat_rough=0.08, specular=0.6)
        self.m_sclera = make_pbr_mat("Curly_Sclera", "FCF9F2", rough=0.31, coat=.14, coat_rough=.14)
        self.m_iris = make_pbr_mat("Curly_Iris_Amber", "6E3810", rough=0.06, coat=1.0, coat_rough=0.02)
        self.m_pupil = make_pbr_mat("Curly_Pupil", "070608", rough=0.02, coat=1.0, coat_rough=0.01)
        self.m_brow = make_stylized_coat_mat(
            "Curly_Brow_Dark", "341709", "5A2D16", rough=0.40, sheen=0.25, bump_strength=0.015
        )
        self.m_tooth = make_pbr_mat("Curly_Ivory_Tooth", "FFFDF5", rough=0.14, coat=0.6)
        self.m_tongue = make_pbr_mat("Curly_Tongue", "E35D6C", rough=0.24, coat=0.45, sss=0.35)
        self.m_mouth_in = make_pbr_mat("Curly_Mouth_Dark", "2E0E13", rough=0.55)
        self.m_bowtie = make_stylized_coat_mat(
            "Curly_Bowtie_Teal", "13757E", "33B0BC", rough=0.32, sheen=0.48, sss=0.04, bump_strength=0.012
        )

        # Feet planted firmly on studio floor (local z = 0)
        self.feet_grp = make_obj("Curly_Feet", None, self.root)
        for side, sx in (("L", -1.0), ("R", 1.0)):
            foot = make_obj(f"Curly_Foot_{side}", None, self.feet_grp, loc=(sx * 0.064, -0.018, 0.0))
            make_sphere(f"Curly_FootPad_{side}", self.m_fur_dark, foot, loc=(0.0, -0.015, 0.019), scale=(0.036, 0.062, 0.020))
            for ti, tx in enumerate((-0.016, 0.0, 0.016)):
                make_sphere(
                    f"Curly_Toe_{side}_{ti}",
                    self.m_fur_dark,
                    foot,
                    loc=(tx, -0.062, 0.014),
                    scale=(0.011, 0.020, 0.013),
                )
            # Lower leg calves
            make_capsule(
                f"Curly_Leg_{side}",
                self.m_fur,
                foot,
                loc=(0.0, 0.012, 0.028),
                radius=0.037,
                length=0.122,
                rot=(0.10, -sx * 0.07, 0.0),
            )

        # Pelvis / body pivot (drives breathing, lean, proud nod, shock jump!)
        self.pelvis = make_obj("Curly_Pelvis", None, self.root, loc=(0.0, 0.0, 0.172))

        # Sculpted stylized torso (confident pear silhouette, sleek waist, NOT a round wool ball!)
        torso_rows = [
            (-0.025, 0.092, 0.082, 0.0, 0.005),
            (0.025, 0.114, 0.102, 0.0, 0.002),
            (0.095, 0.108, 0.098, 0.0, -0.004),
            (0.165, 0.092, 0.086, 0.0, -0.008),
            (0.228, 0.078, 0.074, 0.0, -0.008),
            (0.268, 0.056, 0.054, 0.0, -0.005),
        ]
        self.torso = make_loft("Curly_Torso", self.m_fur, torso_rows, parent=self.pelvis, segs=32)

        # Sleek teardrop cream belly patch
        belly_rows = [
            (0.005, 0.048, 0.024, 0.0, -0.076),
            (0.055, 0.076, 0.032, 0.0, -0.085),
            (0.120, 0.070, 0.030, 0.0, -0.082),
            (0.185, 0.054, 0.025, 0.0, -0.074),
            (0.235, 0.036, 0.018, 0.0, -0.062),
        ]
        make_loft("Curly_Belly", self.m_cream, belly_rows, parent=self.torso, segs=24)

        # Signature Teal Satin Bow Tie under chin
        self.bowtie = make_obj("Curly_Bowtie", None, self.torso, loc=(0.0, -0.087, 0.247), scale=(1.17, 1, 1.73))
        make_sphere("Bowtie_Knot", self.m_bowtie, self.bowtie, loc=(0, -0.004, 0), scale=(0.018, 0.015, 0.016))
        for side, sx in (("L", -1.0), ("R", 1.0)):
            wing_rows = [
                (0.0, 0.009, 0.009, 0.0, 0.0),
                (0.022, 0.014, 0.019, 0.0, 0.0),
                (0.044, 0.011, 0.026, 0.0, 0.0),
                (0.054, 0.007, 0.022, 0.0, 0.0),
            ]
            make_loft(
                f"Bowtie_Wing_{side}",
                self.m_bowtie,
                wing_rows,
                parent=self.bowtie,
                loc=(sx * 0.006, -0.002, 0.0),
                rot=(0.0, sx * pi * 0.5, -sx * 0.14),
                segs=18,
            )

        # GIANT ARCHITECTURAL SPIRAL TAIL (signature "?" silhouette!)
        self.tail_pivot = make_obj("Curly_Tail_Pivot", None, self.pelvis, loc=(-0.015, 0.078, 0.045))
        self._build_spiral_tail()

        # NECK & HEAD
        self.head_pivot = make_obj("Curly_Head_Pivot", None, self.torso, loc=(0.0, -0.008, 0.278))
        self._build_head()

        # ARTICULATED ARMS (Right arm uses 2-bone IK for comb; Left arm has expressive poses)
        self.l_arm_len1, self.l_arm_len2 = 0.125, 0.125
        self.r_arm_len1, self.r_arm_len2 = 0.163, 0.163
        self._build_arms()

    def _build_spiral_tail(self):
        """Sculpted lush spiral squirrel tail with sleek inner cream ribbon."""
        from feather import path
        import numpy as np
        # Continuous arc from the hip through the outer sweep to the rolled tip.
        u = np.linspace(0,1,106)
        line = path([(0,0),(-105,120),(-167,305),(-139,555),
                     (-122,750),(157,732),(123,539),
                     (102,425),(-52,411),(-63,528),
                     (-69,612),(63,638),(59,555),
                     (57,512),(1,506),(-7,553)],u)
        radius = np.interp(u,[0,.13,.27,.48,.63,.89,1],[.051,.088,.104,.094,.070,.043,.007])
        depth = .17*np.sin(u*pi*.74) - .11*u
        make_tube_along_points("Curly_Tail_Main",self.m_fur,
            [(x,y,z) for (x,z),y in zip(line,depth)],
            [(r,r*1.06) for r in radius],parent=self.tail_pivot,segs=28)
        k=31
        accent=np.clip((u[k:]-.29)*5,0,1)
        make_tube_along_points("Curly_Tail_Cream",self.m_cream,
            [(x,y-r*.93,z) for (x,z),y,r in zip(line[k:],depth[k:],radius[k:])],
            [(r*a*.62+.001,r*a*.50+.001) for r,a in zip(radius[k:],accent)],parent=self.tail_pivot,segs=20)

    def _build_head(self):
        hp = self.head_pivot
        # Sleek sculpted cranium (slightly wider at cheeks, clean brow shelf)
        head_rows = [
            (-0.012, 0.072, 0.068, 0.0, 0.004),
            (0.025, 0.112, 0.104, 0.0, -0.004),
            (0.072, 0.126, 0.114, 0.0, -0.006),
            (0.122, 0.116, 0.108, 0.0, 0.002),
            (0.168, 0.094, 0.092, 0.0, 0.010),
            (0.202, 0.056, 0.056, 0.0, 0.014),
            (0.214, 0.020, 0.020, 0.0, 0.015),
        ]
        make_loft("Curly_Head_Mesh", self.m_fur, head_rows, parent=hp, segs=32)

        # Expressive cream cheek pouches & sleek muzzle
        for side, sx in (("L", -1.0), ("R", 1.0)):
            make_sphere(
                f"Curly_Cheek_{side}",
                self.m_cream,
                hp,
                loc=(sx * 0.064, -0.076, 0.052),
                scale=(0.062, 0.056, 0.052),
                rot=(0.08, 0.0, sx * 0.22),
            )
        # Central muzzle bridge
        make_sphere("Curly_Muzzle", self.m_cream, hp, loc=(0.0, -0.105, 0.068), scale=(0.054, 0.052, 0.044))
        # Upper snout bridge (chestnut)
        make_sphere("Curly_SnoutBridge", self.m_fur, hp, loc=(0.0, -0.096, 0.098), scale=(0.038, 0.048, 0.030))
        # Cute glossy dark-cocoa button nose
        make_sphere("Curly_Nose", self.m_nose, hp, loc=(0.0, -0.148, 0.084), scale=(0.023, 0.018, 0.017))

        # Two crisp buck teeth under upper lip
        for ti, tx in enumerate((-0.0105, 0.0105)):
            make_box(
                f"Curly_Tooth_{ti}",
                self.m_tooth,
                hp,
                loc=(tx, -0.155, 0.033),
                size=(0.017, 0.011, 0.026),
                rot=(0.14, 0.0, 0.0),
                bevel=0.0025,
            )

        # Expressive Jaw + Shock "O" Mouth + Concentration Tongue Blep!
        self.jaw = make_obj("Curly_Jaw", None, hp, loc=(0.0, -0.088, 0.040))
        make_sphere("Curly_Chin", self.m_cream, self.jaw, loc=(0.0, -0.025, -0.024), scale=(0.039, 0.029, 0.019))
        # Dark mouth cavity (scales open during shock jaw drop!)
        self.mouth_cavity = make_sphere(
            "Curly_MouthCavity", self.m_mouth_in, hp, loc=(0.0, -0.132, 0.036), scale=(0.024, 0.018, 0.004)
        )
        # Cute concentration tongue peeking out corner of mouth during careful combing
        self.tongue = make_sphere(
            "Curly_Tongue",
            self.m_tongue,
            hp,
            loc=(-0.032, -0.145, 0.028),
            scale=(0.014, 0.018, 0.007),
            rot=(0.35, 0.25, -0.35),
        )

        # EXPRESSIVE EYES (glossy cornea + iris + pupil + articulated upper/lower eyelids!)
        self.eyes = {}
        self.pupils = {}
        self.lids_u = {}
        self.lids_l = {}
        self.brows = {}
        self.ears = {}

        eye_r = 0.038
        for side, sx in (("L", -1.0), ("R", 1.0)):
            # Socket frame
            sock = make_obj(f"Curly_EyeSocket_{side}", None, hp, loc=(sx * 0.046, -0.101, 0.122))
            # Eyeball pivot (rotates for look_at!)
            eye_piv = make_obj(f"Curly_EyePivot_{side}", None, sock)
            make_sphere(f"Curly_Sclera_{side}", self.m_sclera, eye_piv, scale=(eye_r, eye_r, eye_r * 1.01), segs=28, rings=18)
            make_sphere(
                f"Curly_Iris_{side}",
                self.m_iris,
                eye_piv,
                loc=(0.0, -eye_r * 0.84, 0.0),
                scale=(eye_r * 0.56, eye_r * 0.24, eye_r * 0.62),
            )
            pupil = make_sphere(
                f"Curly_Pupil_{side}",
                self.m_pupil,
                eye_piv,
                loc=(0.0, -eye_r * 0.96, 0.0),
                scale=(eye_r * 0.34, eye_r * 0.14, eye_r * 0.38),
            )
            self.eyes[side] = eye_piv
            self.pupils[side] = pupil

            # Articulated upper & lower eyelid shells
            lid_u_piv = make_obj(f"Curly_LidU_Piv_{side}", None, sock)
            make_eyelid_shell(f"Curly_LidU_{side}", self.m_fur, lid_u_piv, eye_r * 1.11, upper=True)
            lid_l_piv = make_obj(f"Curly_LidL_Piv_{side}", None, sock)
            make_eyelid_shell(f"Curly_LidL_{side}", self.m_fur, lid_l_piv, eye_r * 1.10, upper=False)
            self.lids_u[side] = lid_u_piv
            self.lids_l[side] = lid_l_piv

            # Bold sculpted dark eyebrow arc (can furrow or pop high off brow!)
            brow_base_loc = (sx * 0.050, -0.118, 0.162)
            brow_piv = make_obj(f"Curly_Brow_{side}", None, hp, loc=brow_base_loc)
            b_pts = [
                (-sx * 0.028, 0.008, -0.004),
                (0.0, -0.004, 0.007),
                (sx * 0.032, 0.012, -0.002),
            ]
            b_rad = [(0.009, 0.008), (0.011, 0.009), (0.007, 0.007)]
            make_tube_along_points(f"Curly_BrowMesh_{side}", self.m_brow, b_pts, b_rad, parent=brow_piv, segs=14)
            self.brows[side] = (brow_piv, V(brow_base_loc))

            # Pointed sculpted squirrel ears
            ear_piv = make_obj(
                f"Curly_Ear_{side}",
                None,
                hp,
                loc=(sx * 0.072, 0.005, 0.184),
                rot=(0.08, sx * 0.24, sx * 0.15),
            )
            ear_rows = [
                (0.0, 0.032, 0.020, 0.0, 0.0),
                (0.032, 0.036, 0.022, 0.0, -0.002),
                (0.068, 0.024, 0.016, 0.0, -0.004),
                (0.098, 0.008, 0.008, 0.0, -0.003),
            ]
            make_loft(f"Curly_EarOuter_{side}", self.m_fur, ear_rows, parent=ear_piv, segs=20)
            ear_in_rows = [
                (0.010, 0.018, 0.008, 0.0, -0.014),
                (0.038, 0.022, 0.009, 0.0, -0.015),
                (0.070, 0.012, 0.006, 0.0, -0.012),
            ]
            make_loft(f"Curly_EarInner_{side}", self.m_ear_in, ear_in_rows, parent=ear_piv, segs=16)
            # Sleek pointed ear tip accent
            make_cylinder(
                f"Curly_EarTip_{side}",
                self.m_fur_dark,
                ear_piv,
                loc=(0.0, -0.002, 0.105),
                r1=0.008,
                r2=0.001,
                depth=0.022,
                segs=12,
            )
            self.ears[side] = ear_piv

    def _build_arms(self):
        # LEFT ARM (expressive hip / balance / shock gesture arm)
        self.shoulder_l = make_obj("Curly_Shoulder_L", None, self.torso, loc=(-0.088, -0.008, 0.215))
        make_capsule("Curly_UpperArm_L", self.m_fur, self.shoulder_l, radius=0.027, length=self.l_arm_len1, rot=(pi, 0, 0))
        self.elbow_l = make_obj("Curly_Elbow_L", None, self.shoulder_l, loc=(0.0, 0.0, -self.l_arm_len1))
        make_capsule("Curly_Forearm_L", self.m_fur, self.elbow_l, radius=0.023, length=self.l_arm_len2, rot=(pi, 0, 0))
        self.paw_l = make_obj("Curly_Paw_L", None, self.elbow_l, loc=(0.0, 0.0, -self.l_arm_len2))
        make_sphere("Curly_Palm_L", self.m_fur_dark, self.paw_l, loc=(0, 0, -0.012), scale=(0.024, 0.020, 0.026))
        for fi, fx in enumerate((-0.012, 0.0, 0.012)):
            make_sphere(f"Curly_Finger_L_{fi}", self.m_fur_dark, self.paw_l, loc=(fx, -0.008, -0.036), scale=(0.007, 0.007, 0.015))

        # RIGHT ARM (2-bone IK chain holding the glossy red comb!)
        self.shoulder_r_anchor = make_obj("Curly_Shoulder_R_Anchor", None, self.torso, loc=(0.088, -0.012, 0.215))
        # World-driven IK limb segments (updated per pose via exact 2-bone IK!)
        self.upper_r = make_obj("Curly_UpperArm_R", None, None)
        make_capsule("Curly_UpperArm_R_Mesh", self.m_fur, self.upper_r, radius=0.027, length=self.r_arm_len1)
        self.fore_r = make_obj("Curly_Forearm_R", None, None)
        make_capsule("Curly_Forearm_R_Mesh", self.m_fur, self.fore_r, radius=0.023, length=self.r_arm_len2)
        self.paw_r = make_obj("Curly_Paw_R", None, None)
        make_sphere("Curly_Palm_R", self.m_fur_dark, self.paw_r, loc=(0.0, 0.0, 0.0), scale=(0.031, 0.029, 0.030))
        # Curled gripping fingers wrapping neatly around the red comb handle!
        for fi, fx in enumerate((-0.015, 0.0, 0.015)):
            make_sphere(
                f"Curly_GripFinger_R_{fi}",
                self.m_fur_dark,
                self.paw_r,
                loc=(fx, -0.025, 0.008),
                scale=(0.0085, 0.011, 0.014),
            )
        make_sphere("Curly_Thumb_R", self.m_fur_dark, self.paw_r, loc=(-0.018, -0.019, -0.013), scale=(0.009, 0.013, 0.008))
        # Socket where RedComb attaches cleanly inside Curly's right paw
        self.comb_socket = make_obj("Curly_Comb_Socket", None, self.paw_r, loc=(0.060, 0.0, 0.004))

    def attach_comb(self, comb) -> None:
        comb.root.parent = self.comb_socket
        comb.root.location = (0.0, 0.0, 0.0)
        comb.root.rotation_euler = (0.0, 0.0, 0.0)

    def pose(
        self,
        *,
        body_lean: tuple[float, float, float] = (0.0, 0.0, 0.0),
        body_bob: float = 0.0,
        body_squash: float = 1.0,
        head_rot: tuple[float, float, float] = (0.0, 0.0, 0.0),
        squint_l: float = 0.0,
        squint_r: float = 0.0,
        lower_lid_l: float = 0.0,
        lower_lid_r: float = 0.0,
        brow_l_h: float = 0.0,
        brow_r_h: float = 0.0,
        brow_l_tilt: float = 0.0,
        brow_r_tilt: float = 0.0,
        pupil_scale: float = 1.0,
        jaw_open: float = 0.0,
        tongue_out: float = 0.0,
        ear_pin: float = 0.0,
        tail_sway: float = 0.0,
        tail_droop: float = 0.0,
        tail_puff: float = 1.0,
        left_arm_rot: tuple[float, float, float] = (0.25, -0.35, -0.25),
        left_elbow_rot: tuple[float, float, float] = (-0.85, 0.0, 0.35),
        hand_r_world: V | None = None,
        working_reach: float = 0.0,
        comb_world_euler: tuple[float, float, float] = (0.0, 0.0, 0.0),
        look_target: V | None = None,
    ) -> None:
        # Pelvis squash/stretch, bob & lean
        inv_s = 1.0 / sqrt(max(0.75, body_squash))
        self.pelvis.location = (0.0, 0.0, 0.172 + body_bob)
        self.pelvis.rotation_euler = body_lean
        self.pelvis.scale = (inv_s, inv_s, body_squash)

        # Head rotation (e.g. signature right tilt + slight forward lean)
        self.head_pivot.rotation_euler = (head_rot[0], head_rot[1], head_rot[2]*.69)

        # Tail dynamics
        self.tail_pivot.rotation_euler = (tail_droop*.48 - body_lean[0]*.6, tail_sway*.41 - body_lean[1]*.76, tail_sway * .26)
        self.tail_pivot.scale = (tail_puff, tail_puff, tail_puff)

        # Eyelids (positive X rotation rotates upper lid DOWN over -Y front of eye; negative opens wider)
        self.lids_u["L"].rotation_euler = (lerp(-1.30, 0.24, squint_l), 0.0, 0.0)
        self.lids_u["R"].rotation_euler = (lerp(-1.30, 0.24, squint_r), 0.0, 0.0)
        self.lids_l["L"].rotation_euler = (lerp(1.20, -.16, max(lower_lid_l, squint_l*.90)), 0.0, 0.0)
        self.lids_l["R"].rotation_euler = (lerp(1.20, -.16, max(lower_lid_r, squint_r*.90)), 0.0, 0.0)

        # Pupils (shrink on shock for maximum cartoon wide-eyed pop!)
        eye_r = 0.038
        for side in ("L", "R"):
            self.pupils[side].scale = (
                eye_r * 0.34 * pupil_scale,
                eye_r * 0.14,
                eye_r * 0.38 * pupil_scale,
            )

        # Eyebrows (can furrow sharply OR physically shoot high up in shock!)
        for side, h, tilt, sx in (("L", brow_l_h, brow_l_tilt, -1.0), ("R", brow_r_h, brow_r_tilt, 1.0)):
            piv, base_loc = self.brows[side]
            piv.location = (base_loc.x, base_loc.y - max(0.0, h) * 0.15, base_loc.z + h)
            piv.rotation_euler = (0.0, sx * tilt, 0.0)

        # Jaw, shock "O" mouth & cute concentration tongue
        self.jaw.rotation_euler = (jaw_open * 0.58, 0.0, 0.0)
        self.jaw.location = (0.0, -0.088 + jaw_open * 0.008, 0.040 - jaw_open * 0.012)
        self.mouth_cavity.scale = (
            0.022 + jaw_open * 0.014,
            0.016,
            0.003 + jaw_open * 0.030,
        )
        self.mouth_cavity.location = (0.0, -0.134, 0.037 - jaw_open * 0.019)
        self.tongue.scale = (
            0.014 * max(0.01, tongue_out),
            0.019 * max(0.01, tongue_out),
            0.007 * max(0.01, tongue_out),
        )

        # Ears (pin back on shock!)
        for side, sx in (("L", -1.0), ("R", 1.0)):
            self.ears[side].rotation_euler = (0.08 - ear_pin * 0.55, sx * (0.24 + ear_pin * 0.35), sx * 0.15)

        # Left arm (on hip / expressive counterweight)
        self.shoulder_l.rotation_euler = (-.26, .98 + left_arm_rot[1]*.28, .10)
        self.elbow_l.rotation_euler = (-.85 + left_elbow_rot[1], -2.22 - left_elbow_rot[0]*.33, .4)

        # Right arm 2-bone IK to exact comb world position!
        b.context.view_layer.update()
        if hand_r_world is not None:
            sh_w = self.shoulder_r_anchor.matrix_world.translation.copy()
            # The shoulder blade rises with the arm. Direct the elbow clear of both faces.
            reach = clamp((hand_r_world.z-.47)/.20)
            reach = reach*reach*(3-2*reach)
            sh_w.z += reach*.064
            elbow_rest = V((.105 + .064*reach, -.10, -.24+.16*reach))
            pole_w = sh_w + elbow_rest.lerp(V((-.096,-.20,-.086)),working_reach)
            elbow_w, hand_w = _solve_2bone_ik(sh_w, hand_r_world, self.r_arm_len1, self.r_arm_len2, pole_w)

            self.upper_r.location = sh_w
            self.upper_r.rotation_mode = "QUATERNION"
            self.upper_r.rotation_quaternion = (elbow_w - sh_w).to_track_quat("Z", "Y")

            self.fore_r.location = elbow_w
            self.fore_r.rotation_mode = "QUATERNION"
            self.fore_r.rotation_quaternion = (hand_w - elbow_w).to_track_quat("Z", "Y")

            self.paw_r.location = hand_w
            self.paw_r.rotation_mode = "XYZ"
            self.paw_r.rotation_euler = comb_world_euler

        # Eye tracking
        if look_target is not None:
            _aim_eyeball(self.eyes["L"], look_target)
            _aim_eyeball(self.eyes["R"], look_target)


class PipDuckling:
    """Pip (小鸭啾啾) — adorable sunlit golden duckling with physics-driven '?' curl feather."""

    def __init__(self, loc=(0.165, 0.0, 0.215), yaw: float = -0.24):
        self.root = make_obj("Pip_Root", None, None, loc=loc, rot=(0.0, 0.0, yaw))

        # Lemon felt with a darker golden vane.
        self.m_yellow = make_stylized_coat_mat(
            "Pip_Plumage_Gold", "FFC629", "FFF08C", rough=0.45, sheen=0.38, sss=0.22, bump_scale=120.0, bump_strength=0.014
        )
        self.m_belly = make_stylized_coat_mat(
            "Pip_Plumage_CreamGold", "FFE273", "FFF7BA", rough=0.48, sheen=0.34, sss=0.22, bump_strength=0.012
        )
        self.m_curl = make_stylized_coat_mat(
            "Pip_Hero_Curl_Gold", "FFB912", "FFF59E", rough=0.34, sheen=0.46, sss=0.24, bump_strength=0.010, specular=0.52
        )
        self.m_orange = make_pbr_mat(
            "Pip_Bill_Tangerine", "F47418", rough=0.26, coat=0.38, coat_rough=0.12, sss=0.18, specular=0.55
        )
        self.m_sclera = make_pbr_mat("Pip_Sclera", "FFFDF8", rough=0.32, coat=.15, coat_rough=.15)
        self.m_iris = make_pbr_mat("Pip_Iris_WarmDark", "3A2112", rough=0.05, coat=1.0, coat_rough=0.015)
        self.m_pupil = make_pbr_mat("Pip_Pupil", "050507", rough=0.02, coat=1.0, coat_rough=0.01)
        self.m_mote = make_pbr_mat("Pip_Snap_Sparkle", "FFE268", rough=0.25, emit_hex="FFD84A", emit_strength=6.0)

        # Cute orange webbed feet planted solidly on stool top (local z = 0)
        for side, sx in (("L", -1.0), ("R", 1.0)):
            foot = make_obj(f"Pip_Foot_{side}", None, self.root, loc=(sx * 0.042, -0.008, 0.0), rot=(0, 0, sx * 0.14))
            make_cylinder(f"Pip_Ankle_{side}", self.m_orange, foot, loc=(0, 0.006, 0.016), r1=0.010, r2=0.012, depth=0.026)
            # Webbed paddle foot (3 fanned toes + soft web)
            for ang in (-0.34, 0.0, 0.34):
                make_sphere(
                    f"Pip_Toe_{side}_{ang:.1f}",
                    self.m_orange,
                    foot,
                    loc=(sin(ang) * 0.026, -0.022 * cos(ang) - 0.005, 0.0075),
                    scale=(0.011, 0.026, 0.0075),
                    rot=(0.0, 0.0, ang),
                )
            make_sphere(f"Pip_Web_{side}", self.m_orange, foot, loc=(0.0, -0.018, 0.0065), scale=(0.028, 0.020, 0.0055))

        # Body pivot (squash & stretch, gentle breathing, recoil bob on BOING!)
        self.body_pivot = make_obj("Pip_Body_Pivot", None, self.root, loc=(0.0, 0.0, 0.024))
        body_rows = [
            (0.0, 0.058, 0.058, 0.0, 0.0),
            (0.036, 0.086, 0.088, 0.0, 0.004),
            (0.082, 0.082, 0.084, 0.0, 0.002),
            (0.128, 0.064, 0.064, 0.0, -0.002),
            (0.156, 0.046, 0.046, 0.0, -0.002),
        ]
        make_loft("Pip_Body", self.m_yellow, body_rows, parent=self.body_pivot, segs=32)
        make_sphere("Pip_BellyPatch", self.m_belly, self.body_pivot, loc=(0.0, -0.052, 0.068), scale=(0.058, 0.044, 0.058))
        # Cute pert duck tail nub at rear
        make_sphere("Pip_TailNub", self.m_yellow, self.body_pivot, loc=(0.0, 0.082, 0.062), scale=(0.032, 0.036, 0.022), rot=(0.45, 0, 0))

        # Sculpted mini duckling wings
        self.wings = {}
        for side, sx in (("L", -1.0), ("R", 1.0)):
            wp = make_obj(f"Pip_WingPivot_{side}", None, self.body_pivot, loc=(sx * 0.074, 0.004, 0.104))
            w_rows = [
                (0.0, 0.014, 0.022, 0.0, 0.0),
                (-0.024, 0.018, 0.030, sx * 0.010, 0.004),
                (-0.056, 0.014, 0.026, sx * 0.018, 0.008),
                (-0.078, 0.006, 0.012, sx * 0.022, 0.010),
            ]
            make_loft(f"Pip_Wing_{side}", self.m_yellow, w_rows, parent=wp, segs=18)
            self.wings[side] = wp

        # Head pivot
        self.head_pivot = make_obj("Pip_Head_Pivot", None, self.body_pivot, loc=(0.0, -0.004, 0.154))
        head_rows = [
            (-0.008, 0.052, 0.050, 0.0, 0.0),
            (0.022, 0.086, 0.082, 0.0, -0.002),
            (0.064, 0.094, 0.090, 0.0, -0.002),
            (0.110, 0.086, 0.084, 0.0, 0.0),
            (0.146, 0.060, 0.058, 0.0, 0.002),
            (0.164, 0.024, 0.024, 0.0, 0.002),
        ]
        make_loft("Pip_Head", self.m_yellow, head_rows, parent=self.head_pivot, segs=32)

        # Cute sculpted two-part tangerine duckbill
        self.bill_upper = make_obj("Pip_Bill_Upper_Piv", None, self.head_pivot, loc=(0.0, -0.084, 0.062))
        make_sphere(
            "Pip_Bill_Upper",
            self.m_orange,
            self.bill_upper,
            loc=(0.0, -0.020, 0.006),
            scale=(0.034, 0.032, 0.013),
            rot=(-0.12, 0.0, 0.0),
        )
        self.bill_lower = make_obj("Pip_Bill_Lower_Piv", None, self.head_pivot, loc=(0.0, -0.082, 0.054))
        make_sphere(
            "Pip_Bill_Lower",
            self.m_orange,
            self.bill_lower,
            loc=(0.0, -0.016, -0.004),
            scale=(0.028, 0.026, 0.009),
            rot=(0.12, 0.0, 0.0),
        )

        # Big bright expressive eyes with exact look_at tracking!
        self.eyes = {}
        self.lids_u = {}
        self.lids_l = {}
        eye_r = 0.026
        for side, sx in (("L", -1.0), ("R", 1.0)):
            sock = make_obj(f"Pip_EyeSocket_{side}", None, self.head_pivot, loc=(sx * 0.044, -0.075, 0.088))
            ep = make_obj(f"Pip_EyePivot_{side}", None, sock)
            make_sphere(f"Pip_Sclera_{side}", self.m_sclera, ep, scale=(eye_r, eye_r, eye_r * 1.01), segs=26, rings=16)
            make_sphere(
                f"Pip_Iris_{side}",
                self.m_iris,
                ep,
                loc=(0.0, -eye_r * 0.84, 0.0),
                scale=(eye_r * 0.62, eye_r * 0.24, eye_r * 0.66),
            )
            make_sphere(
                f"Pip_Pupil_{side}",
                self.m_pupil,
                ep,
                loc=(0.0, -eye_r * 0.96, 0.0),
                scale=(eye_r * 0.42, eye_r * 0.14, eye_r * 0.46),
            )
            self.eyes[side] = ep

            lu = make_obj(f"Pip_LidU_Piv_{side}", None, sock)
            make_eyelid_shell(f"Pip_LidU_{side}", self.m_yellow, lu, eye_r * 1.11, upper=True)
            ll = make_obj(f"Pip_LidL_Piv_{side}", None, sock)
            make_eyelid_shell(f"Pip_LidL_{side}", self.m_yellow, ll, eye_r * 1.10, upper=False)
            self.lids_u[side] = lu
            self.lids_l[side] = ll

        self.curl_root = make_obj("Pip_Curl_Root", None, self.head_pivot, loc=(0, -0.004, 0.162))
        self.feather = Feather(self.curl_root, self.m_curl)

        # 3 tiny golden snap sparkles hidden until the BOING moment!
        self.snap_motes = []
        for i in range(3):
            m = make_sphere(f"Pip_SnapSparkle_{i}", self.m_mote, self.head_pivot, loc=(0, 0, 0.22), scale=(0.0001, 0.0001, 0.0001), segs=10, rings=8)
            self.snap_motes.append(m)

    def crown_world_pos(self) -> V:
        b.context.view_layer.update()
        return self.curl_root.matrix_world.translation.copy()

    def pose(
        self,
        *,
        body_bob: float = 0.0,
        body_squash: float = 1.0,
        body_tilt: tuple[float, float, float] = (0.0, 0.0, 0.0),
        head_rot: tuple[float, float, float] = (0.0, 0.0, 0.0),
        blink: float = 0.0,
        happy_squint: float = 0.0,
        bill_open: float = 0.0,
        wing_flap: float = 0.0,
        curl_amount: float = 1.0,
        press_angle: float = 0.0,
        curl_whip_x: float = 0.0,
        curl_twist_z: float = 0.0,
        snap_burst: float = 0.0,
        look_target: V | None = None,
    ) -> None:
        inv_s = 1.0 / sqrt(max(0.75, body_squash))
        self.body_pivot.location = (0.0, 0.0, 0.024 + body_bob)
        self.body_pivot.rotation_euler = body_tilt
        self.body_pivot.scale = (inv_s, inv_s, body_squash)

        self.head_pivot.rotation_euler = head_rot

        # Bill smile / happy chirp
        self.bill_upper.rotation_euler = (-bill_open * 0.16, 0.0, 0.0)
        self.bill_lower.rotation_euler = (bill_open * 0.36, 0.0, 0.0)

        # Wings flutter
        self.wings["L"].rotation_euler = (-0.16, 0.18 + wing_flap * 1.28, -0.12)
        self.wings["R"].rotation_euler = (-0.16, -0.18 - wing_flap * 1.28, 0.12)

        # Blink & happy lower-cheek push
        for side in ("L", "R"):
            self.lids_u[side].rotation_euler = (lerp(-1.34, .06, blink), 0.0, 0.0)
            self.lids_l[side].rotation_euler = (lerp(1.28, .04, max(blink, happy_squint)), 0.0, 0.0)

        self.curl_root.rotation_euler = (0, press_angle * .035, curl_twist_z)
        self.feather.pose(curl_amount, curl_whip_x)

        # Snap sparkles burst right on the BOING!
        for i, m in enumerate(self.snap_motes):
            if snap_burst <= 0.001:
                m.scale = (0.0001, 0.0001, 0.0001)
            else:
                ang = 0.35 + i * 1.3
                dist = 0.045 + 0.085 * snap_burst
                sz = 0.0038 * sin(clamp(snap_burst, 0.0, 1.0) * pi)
                m.location = (
                    0.03 + cos(ang) * dist,
                    -0.02 + 0.02 * sin(ang),
                    0.266 + sin(ang) * dist * .85,
                )
                m.scale = (max(0.0001, sz), max(0.0001, sz), max(0.0001, sz))

        # Exact eye tracking toward comb or Curly!
        if look_target is not None:
            _aim_eyeball(self.eyes["L"], look_target, max_yaw=0.62, max_pitch=0.58)
            _aim_eyeball(self.eyes["R"], look_target, max_yaw=0.62, max_pitch=0.58)
