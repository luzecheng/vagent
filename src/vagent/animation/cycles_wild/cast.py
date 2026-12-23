"""Ash and mother. A rigid-piece armature with four two-link leg solvers."""

from kit import *


class Wolf:
    def __init__(self, adult=False):
        self.adult = adult
        name = "Mother" if adult else "Ash"
        data = D.armatures.new(name + " Skeleton")
        rig = self.rig = obj(name, data)
        rig.show_in_front = True
        b.context.view_layer.objects.active = rig
        rig.select_set(True)
        b.ops.object.mode_set(mode="EDIT")
        bones = {}
        offsets = {}

        def joint(label, par, offset, l=0.1):
            j = data.edit_bones.new(label)
            bones[label] = j
            if par:
                j.parent = bones[par]
            j.head = (j.parent.head if par else V()) + V(offset)
            j.tail = j.head + V((0, l, 0))
            offsets[label] = l

        joint("Spine", None, (0, 0, 0.84), 0.56)
        joint("Neck", "Spine", (0, -0.45, 0.232), 0.15)
        joint("Head", "Neck", (0, -0.167, 0.257), 0.32)
        joint("Jaw", "Head", (0, -0.36, -0.168))
        joint("Tail", "Spine", (0, 0.54, 0.105), 0.32)
        joint("Tip", "Tail", (0, 0.49, -0.08), 0.25)
        self.legs = []
        for k in [-1, 1]:
            side = ".L" if k < 0 else ".R"
            joint("Ear" + side, "Head", (k * 0.314, 0.038, 0.35), 0.16)
            joint("Eye" + side, "Head", (k * 0.246, -0.407, 0.081))
            joint("Brow" + side, "Head", (k * 0.25, -0.417, 0.272))
            for f in [-1, 1]:
                limb = ("Fore" if f == 1 else "Hind") + side
                self.legs.append((k, f, limb))
                joint(limb, "Spine", (k * 0.211, -0.423 * f, -0.055), 0.25)
                joint(limb + " shin", limb, (0, 0, -0.32), 0.24)
                joint(limb + " hock", limb + " shin", (0, 0, -0.31), 0.115)
                joint(limb + " paw", limb + " hock", (0, 0, -0.16), 0.123)
        b.ops.object.mode_set(mode="OBJECT")
        rig.select_set(False)
        self.controls = rig.pose.bones
        anchors = {}
        for label, l in offsets.items():
            m = obj(name + " | " + label, None, rig, (0, -l, 0))
            m.parent_type = "BONE"
            m.parent_bone = label
            m.empty_display_size = 0.025
            anchors[label] = m
            self.controls[label].rotation_mode = "XYZ"
        fur = "807364" if adult else "525e70"
        grey = "beaa91" if adult else "8493a1"
        dk = "50413a" if adult else "303a4b"
        white = "fff1d9"
        cream = "eee2ca"
        coil = "1e1920"
        spine, neck, head = [anchors[t] for t in ("Spine", "Neck", "Head")]

        def coat(p, c, xyz, r, count, length, label, flow=(0, 0.6, -0.75), tint=None, rot=None):
            reduce = 0.78 if adult else 1
            return groom(
                ball(p, c, xyz, r, name + " " + label, 32, rot),
                tint or c,
                int(count * reduce),
                length,
                flow,
            )

        coat(spine, fur, (0, 0.014, 0.028), (0.347, 0.748, 0.389), 7400, 0.063, "flank", tint=grey)
        coat(spine, dk, (0, 0.03, 0.178), (0.302, 0.698, 0.275), 3800, 0.069, "saddle", tint=fur)
        coat(spine, grey, (0, -0.394, 0.044), (0.382, 0.38, 0.44), 5000, 0.074, "shoulders", tint=fur)
        coat(neck, fur, (0, -0.02, -0.028), (0.347, 0.36, 0.395), 3100, 0.06, "ruff")
        coat(spine, white, (0, -0.572, 0.009), (0.295, 0.283, 0.39), 4200, 0.077, "bib", (0, -0.12, -1))
        for j in [-1, 0, 1]:
            loft(
                spine,
                cream,
                (j * 0.125, -0.772, -0.045),
                [
                    (-0.347 + 0.084 * abs(j), 0.003, 0.003, 0.047 * j, 0.031),
                    (-0.183, 0.068, 0.064, 0.021 * j, 0),
                    (-0.066, 0.109, 0.084, 0, 0),
                    (0.139, 0.07, 0.04, 0, 0.027),
                ],
            )
        coat(
            head,
            fur,
            (0, 0, 0.036),
            (0.57, 0.534, 0.552),
            12700,
            0.043,
            "face",
            (0, 1, -0.18),
            tint=grey,
        )
        coat(
            head,
            dk,
            (0, 0.032, 0.159),
            (0.538, 0.487, 0.466),
            7400,
            0.046,
            "crown",
            (0, 0.77, 0.14),
            tint=fur,
        )
        for j in range(3):
            loft(
                head,
                fur,
                (0.076 * (j - 1), 0, 0.526),
                [
                    (-0.03, 0.091, 0.151, 0, 0),
                    (0.098, 0.067, 0.091, 0.031, 0.035),
                    (0.165 - 0.025 * abs(j - 1), 0.003, 0.003, 0.105, 0.121),
                ],
            )
        self.pupils = []
        pupil = mat("100e16", 0.18)
        glint = mat("fff7dd", 0.12, 2.5)
        for k in [-1, 1]:
            side = ".L" if k < 0 else ".R"
            ear = anchors["Ear" + side]
            loft(
                ear,
                dk,
                (0, 0, 0),
                [
                    (-0.149, 0.172, 0.122, 0, 0),
                    (0.064, 0.226, 0.165, 0, 0),
                    (0.24, 0.176, 0.134, 0.022 * k, 0.004),
                    (0.47, 0.091, 0.084, 0.081 * k, 0.01),
                    (0.58, 0.033, 0.033, 0.101 * k, 0),
                    (0.607, 0.002, 0.002, 0.104 * k, 0),
                ],
                "Ear shell",
                24,
            )
            loft(
                ear,
                "b06567",
                (0, -0.013, 0),
                [
                    (0.012, 0.073, 0.032, 0, -0.115),
                    (0.092, 0.153, 0.056, 0, -0.101),
                    (0.223, 0.115, 0.047, 0.026 * k, -0.091),
                    (0.48, 0.004, 0.006, 0.081 * k, -0.056),
                ],
                "Rose velvet",
            )
            coat(
                ear,
                grey,
                (0, -0.106, 0.09),
                (0.125, 0.051, 0.096),
                720,
                0.066,
                "ear fluff",
                (0, -0.2, 1),
                tint=cream,
            )
            coat(
                head,
                grey,
                (k * 0.383, -0.072, -0.095),
                (0.19, 0.267, 0.223),
                1830,
                0.089,
                "sideburn",
                (k * 0.92, 0.16, -0.52),
            )
            coat(
                head,
                white,
                (k * 0.254, -0.275, -0.163),
                (0.294, 0.214, 0.213),
                2200,
                0.042,
                "cheek",
                (k * 0.71, 0.53, -0.31),
            )
            coat(
                head,
                grey,
                (k * 0.243, -0.299, 0.106),
                (0.247, 0.185, 0.265),
                1540,
                0.024,
                "mask",
                (k * 0.58, 0.75, 0.27),
            )
            eye = anchors["Eye" + side]
            eye.rotation_euler.z = k * 0.39
            ball(eye, coil, (0, -0.017, 0.009), (0.154, 0.078, 0.196), "Lash", 32)
            ball(eye, "ffeac8", (0, -0.031, 0.004), (0.143, 0.077, 0.178), "Sclera", 32)
            iris = obj("Gaze", None, eye)
            self.pupils.append(iris)
            ball(iris, "5c270f", (-k * 0.006, -0.077, 0), (0.129, 0.067, 0.166), "Umber", 32)
            ball(
                iris,
                mat("ef8517", 0.29, 0.23),
                (-k * 0.006, -0.085, -0.009),
                (0.116, 0.072, 0.151),
                "Amber",
                36,
            )
            ball(
                iris,
                mat("ffb324", 0.29, 0.15),
                (-k * 0.006, -0.105, -0.031),
                (0.097, 0.061, 0.117),
                "Honey",
                32,
            )
            ball(iris, pupil, (-k * 0.012, -0.118, 0.012), (0.086, 0.067, 0.121), "Pupil", 36)
            ball(iris, glint, (-0.039, -0.174, 0.071), (0.034, 0.013, 0.035), "Catch light")
            ball(iris, glint, (0.036, -0.171, -0.039), (0.012, 0.008, 0.012), "Spark")
            brow = anchors["Brow" + side]
            brow.rotation_euler.z = k * 0.37
            ball(brow, dk, (0, -0.031, 0), (0.124, 0.032, 0.034), "Expression")
            ball(brow, grey, (0, -0.017, 0.029), (0.105, 0.029, 0.026))
        loft(
            head,
            grey,
            (0, -0.444, 0),
            [
                (-0.145, 0.146, 0.115, 0, 0),
                (0.008, 0.112, 0.099, 0, 0),
                (0.213, 0.061, 0.05, 0, 0.017),
                (0.387, 0.002, 0.003, 0, 0.072),
            ],
        )
        lower = anchors["Jaw"]
        ball(lower, cream, (0, -0.184, -0.108), (0.185, 0.229, 0.087), "Chin")
        ball(lower, "3a1723", (0, -0.187, -0.049), (0.18, 0.225, 0.082), "Mouth")
        ball(lower, "df7b79", (0, -0.269, -0.047), (0.133, 0.13, 0.049), "Tongue")
        coat(
            head, white, (0, -0.504, -0.116), (0.232, 0.269, 0.163), 1750, 0.02, "muzzle", (0, -1, -0.36)
        )
        for k in (-1, 1):
            ball(head, white, (k * 0.083, -0.632, -0.16), (0.132, 0.143, 0.105), "Muzzle")
            for i in range(3):
                ball(
                    head,
                    "8e7764",
                    (k * (0.091 + i * 0.041), -0.773 + 0.018 * i, -0.171 + 0.021 * (i % 2)),
                    0.008,
                    "Freckle",
                    12,
                )
        ball(head, mat("191923", 0.26), (0, -0.751, -0.053), (0.149, 0.116, 0.097), "Nose", 36)
        for k in (-1, 1):
            ball(head, "090917", (k * 0.066, -0.843, -0.067), (0.03, 0.019, 0.022), "Nostril")
        coat(
            anchors["Tail"],
            fur,
            (0, 0.294, -0.043),
            (0.137, 0.384, 0.157),
            3400,
            0.082,
            "tail",
            (0, 0.95, -0.26),
            tint=grey,
        )
        coat(
            anchors["Tip"],
            fur,
            (0, 0.187, 0),
            (0.166, 0.322, 0.173),
            2600,
            0.071,
            "brush",
            (0, 0.95, -0.1),
        )
        coat(
            anchors["Tip"],
            white,
            (0, 0.394, 0.008),
            (0.112, 0.211, 0.126),
            1440,
            0.054,
            "brush tip",
            (0, 1, 0.17),
        )
        for k, f, limb in self.legs:
            hip = anchors[limb]
            h = 0.125 if f == 1 else 0.154
            coat(hip, fur, (0, 0, -0.074), (h + 0.018, h + 0.031, 0.264), 1250, 0.041, "upper leg")
            ball(hip, fur, (0, 0, -0.21), (0.111, 0.118, 0.189), "Thigh")
            ball(anchors[limb + " shin"], grey, (0, 0, -0.125), (0.096, 0.091, 0.229), "Shin")
            ball(anchors[limb + " hock"], cream, (0, 0, -0.066), (0.083, 0.082, 0.152), "Hock")
            paw = anchors[limb + " paw"]
            ball(paw, white, (0, -0.044, 0.012), (0.119, 0.155, 0.086), "Paw")
            for j in range(-1, 2):
                ball(paw, white, (j * 0.062, -0.126, 0.001), (0.053, 0.078, 0.064), "Toe", 16)
        self.size = 1.255 if adult else 1.0
        rig.scale = (self.size,) * 3
        self.controls["Head"].scale = (0.88,) * 3 if adult else (1.0,) * 3

    def pose(self, t, a, mood, u, mouth=0):
        pb = self.controls
        running = a in ("chase", "run", "fall")
        walking = a in ("climb", "walk")
        joy = mood == "joy"
        sad = mood == "sad"
        fear = mood == "fear"
        amp = 1.0
        if a == "fall":
            amp = 1 - ease(0.125, 0.205, u)
        if a == "climb":
            amp = 1 - ease(0.46, 0.66, u)
        speed = 1.85 if a == "chase" else 2.28 if running else 1.15
        cycle = t * speed
        ph = cycle * TAU
        leap = 0.275 * pulse(u, 0.43, 0.55, 0.59, 0.74) if a == "chase" else 0
        lift = (0.081 * sin(ph - 0.6) + leap if running else 0.022 * sin(2 * ph) if walking else 0) * amp
        breath = 0.015 * sin(t * 2.8)
        spine = pb["Spine"]
        spine.location.z = lift + breath
        pitch = 0.118 * sin(ph - 0.45) * amp if running else 0.012 * cos(t * 2)
        spine.rotation_euler.x = pitch
        howl = (
            (pulse(u, 0.09, 0.18, 0.31, 0.42) + pulse(u, 0.50, 0.62, 0.72, 0.86)) if a == "howl" else 0
        )
        wipe = pulse(u, 0.09, 0.28, 0.40, 0.58) if a == "wipe" else 0
        sniff = pulse(u, 0.26, 0.49, 0.58, 0.86) if a == "drink" else 0
        rub = pulse(u, 0.14, 0.46, 0.63, 0.91) if a == "nuzzle" else 0
        neck = pb["Neck"]
        neck.location.z = -0.109 * sniff - 0.041 * wipe - 0.05 * sad
        head = pb["Head"]
        tilt = (
            (0.19 if sad else -0.052 if fear else 0)
            + 0.46 * sniff
            + 0.16 * wipe
            - 0.97 * howl
            + rub * (0.295 if self.adult else -0.34)
        )
        yaw = 0.107 * sin(t * 1.74) + {
            "listen": -0.55 * ease(0.12, 0.44, u),
            "chase": -0.18,
            "wipe": 0.63 * ease(0.45, 0.93, u),
            "watch": 0.48 * sin(4 * u),
            "fall": -0.44 * ease(0.39, 0.71, u),
        }.get(a, 0)
        head.rotation_euler = (
            tilt + 0.034 * cos(t * 2.53) - pitch * 0.52,
            0.175 * wipe + 0.125 * rub + (0.17 if a == "listen" else 0.05) * sin(t * 1.87),
            yaw,
        )
        jaw = pb["Jaw"]
        jaw.rotation_euler.x = (
            0.036
            + joy * 0.104
            + running * amp * (0.16 + 0.052 * cos(8 * t))
            + howl * 0.66
            + 0.69 * mouth
        )
        jaw.location.z = 0.065 * (1 - max(joy, amp * running, howl, min(1, mouth * 3)))
        pb["Tail"].rotation_euler = (
            -0.31 - 0.84 * sad + 0.72 * joy + 0.11 * sin(4 * t),
            0,
            (0.58 if joy else 0.19) * sin(t * 6.2),
        )
        pb["Tip"].rotation_euler = (0.21 * sin(4 * t - 0.82) + 0.14, 0, 0.19 * sin(t * 6 - 1.4))
        blink = pulse(t % 3.43, 1.07, 1.145, 1.177, 1.254) + pulse(t % 7.4, 3.81, 3.88, 3.91, 4.01)
        for k, iris in zip([-1, 1], self.pupils):
            side = ".L" if k < 0 else ".R"
            pb["Eye" + side].scale.z = max(
                0.037, (1 - 0.96 * blink - 0.92 * howl - 0.89 * wipe - 0.43 * rub) * (0.81 if sad else 1)
            )
            iris.location = (0.013 * sin(t * 2.23), 0, -0.013 if sad else 0.007 * cos(t * 1.66))
            brow = pb["Brow" + side]
            brow.rotation_euler.y = k * (
                0.41 if sad else 0.29 if fear else -0.28 if mood == "brave" else 0.065
            )
            brow.location.z = 0.021 + 0.014 * sin(t * 3 + k) + 0.029 * fear - 0.032 * sad
            pb["Ear" + side].rotation_euler = (
                -0.58 * running * amp - 0.24 * sad + 0.08 * sin(t * 5 + k),
                k
                * (
                    0.097
                    + 0.56 * sad
                    + 0.33 * fear
                    + 0.058 * cos(4 * t + k)
                    + 0.16 * max(0, sin(t * 4 + k)) ** 9
                ),
                0,
            )
        for k, f, name in self.legs:
            # Stance is linear in world distance, return follows a lifted cycloid.
            q = (
                cycle
                + (
                    (0 if f > 0 else 0.45) + 0.072 * k
                    if running
                    else (0.5 if k > 0 else 0) + (0.75 if f > 0 else 0)
                )
            ) % 1
            duty = 0.36 if running else 0.61
            sw = max(0, (q - duty) / (1 - duty))
            stride = 1 - 2 * q / duty if q < duty else -cos(sw * pi)
            active = amp if running or walking else 0
            swing = active * sin(pi * sw)
            height = (0.282 if running else 0.133) * swing + leap
            hip = V((k * 0.211, -0.423 * f, -0.055))
            base = Euler((pitch, 0, 0)).to_matrix() @ hip + V((0, 0, 0.84 + lift + breath))
            paw = V(
                (
                    k * 0.211,
                    -0.423 * f
                    - (0.354 if running else 0.247) * active * stride
                    + 0.044 * k * f * (1 - active),
                    0.073 + height,
                )
            )
            if k == -1 and f == 1:
                paw = paw.lerp(V((-0.061, -1.184, 1.004)), wipe)
            heel = paw + V((0, 0.029 + 0.127 * (f < 0) + 0.033 * swing, 0.14))
            delta = heel - base
            bend = sqrt(max(0.004, 0.332**2 - delta.length_squared * 0.25))
            knee = (base + heel) * 0.5 + V((0, -delta.z, delta.y)).normalized() * bend * f
            angle = pitch
            sc = V((1, 1, 1))
            for suffix, v, rest in [
                ("", knee - base, 0.32),
                (" shin", heel - knee, 0.31),
                (" hock", paw - heel, 0.16),
            ]:
                bone = pb[name + suffix]
                target = atan2(v.y, -v.z)
                bone.rotation_euler.x = target - angle
                angle = target
                # Translate the following joint to the precise end of the solved segment.
                nextbone = pb[name + {"": " shin", " shin": " hock", " hock": " paw"}[suffix]]
                nextbone.location = (v.x, 0, rest - v.length)
            pb[name + " paw"].rotation_euler.x = (
                -angle + 0.44 * sin(sw * TAU) * active - 0.66 * (k == -1 and f == 1) * wipe
            )
