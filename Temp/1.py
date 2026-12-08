import pandas as pd
import time as tm

data = {
    "班级": ["1班","1班","1班","2班","2班","2班"],
    "姓名": ["张三","李四","王五","赵六","钱七","孙八"],
    "分数": [85, 92, 76, 88, 59, 95]
}

df = pd.DataFrame(data)

for i in df:
    print(i)
    tm.sleep(0.1)

print("\n按班级分组并计算平均分：", df["分数"].min())