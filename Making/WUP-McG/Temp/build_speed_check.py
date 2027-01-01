import sys
import time

sys.path.insert(0, r'E:\WalkUp-Studios\Making\WUP-McG')

import level_builder

for difficulty_name in level_builder.difficulty_table:
    for group_name in ('加减', '纯乘除', '混合', '纯加', '纯除', '减乘'):
        started = time.perf_counter()
        try:
            questions = level_builder.build_level(difficulty_name, group_name, 3)
            used = time.perf_counter() - started
            print('[测速/ED]', difficulty_name, group_name, '3 题耗时 %.3f 秒' % used)
            print('         ', questions[0]['numbers'], '=>', questions[0]['solution'])
        except RuntimeError as error:
            print('[测速/ED]', difficulty_name, group_name, '失败:', error)
