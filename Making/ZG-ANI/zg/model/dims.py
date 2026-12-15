"""天安门的真实尺寸表（单位：米）。

想调比例就改这里，模型会整体跟着变，不用动几何代码。
数值参考：总高约 34.7 m，城台高约 12 m，面阔九间、进深五间、重檐歇山黄琉璃瓦。
"""

DIMS = {
    # 城台（红色大台基）
    "podium_width": 66.0,
    "podium_depth": 30.0,
    "podium_height": 12.0,

    # 城台前的汉白玉须弥座
    "terrace_margin": 2.4,
    "terrace_height": 1.2,

    # 五个券门：中间最大，向两侧递减
    "arches": [
        {"x": 0.0, "width": 7.0, "height": 9.6},
        {"x": -12.5, "width": 4.6, "height": 7.2},
        {"x": 12.5, "width": 4.6, "height": 7.2},
        {"x": -22.5, "width": 3.8, "height": 6.0},
        {"x": 22.5, "width": 3.8, "height": 6.0},
    ],

    # 城楼（木构大殿）
    "hall_width": 56.0,
    "hall_depth": 20.0,
    "hall_column_height": 8.6,
    "hall_column_radius": 0.52,
    "hall_bays": 9,

    # 重檐歇山屋顶
    "roof_lower_rise": 3.6,
    "roof_lower_overhang": 2.6,
    "roof_upper_rise": 5.0,
    "roof_upper_inset": 6.5,
    "roof_tier_gap": 1.5,

    # 台前广场
    "plaza_width": 760.0,
    "plaza_depth": 620.0,

    # 华表
    "huabiao_height": 10.5,
    "huabiao_offset_x": 32.0,
    "huabiao_offset_z": 24.0,
}
