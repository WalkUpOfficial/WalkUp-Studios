import importlib.util, sys
spec = importlib.util.spec_from_file_location("check_module", r"stock_icon_check.py")
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
for siid in (76, 77, 78, 79, 80, 81):
    image = module.get_stock_icon_image(siid, module.SHGSI_LARGEICON)
    image.save(f"siid_{siid}.png")
    print(f"[枚举/ED] siid={siid} -> {image.width()}x{image.height()}")
