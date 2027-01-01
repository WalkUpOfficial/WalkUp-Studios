import random
import itertools

# ========== 关卡生成 : 难度、运算组合、随机数、可解性验算 ==========
# 每一关出多少题
question_count = 10
target_value = 24

# 难度表 : number_count 是这一关给几个数（就是几个按钮格子）, number_max 是随机数上限
# numbers_used_min / numbers_used_max 是“这一关的题保证能用几个数凑出来”的范围
# 这几个数是我先填的默认值，你想改直接改这里
difficulty_table = {
    '简单': {'number_count': 9, 'number_max': 9, 'numbers_used_min': 2, 'numbers_used_max': 3},
    '普通': {'number_count': 9, 'number_max': 13, 'numbers_used_min': 3, 'numbers_used_max': 4},
    '专业': {'number_count': 9, 'number_max': 20, 'numbers_used_min': 4, 'numbers_used_max': 4},
    '超难': {'number_count': 9, 'number_max': 30, 'numbers_used_min': 4, 'numbers_used_max': 4},
}

# 验算规则 : False 表示“从这些数里任选若干凑出 24 就算可解”
# 如果你要每关必须把所有数都用上，把它改成 True
must_use_all_numbers = False

# 任选的时候参与算式的数字个数范围（太小会出现 8×3 这种两个数就秒解的题，
# 太大又要搜很久，所以卡在 3~4 个）
minimum_numbers_used = 3
maximum_numbers_used = 4

# 单次验算允许展开多少个节点，超了就当作这组数验不动，直接换一组
search_node_budget = 60000

operation_symbols = {
    '加': '+',
    '减': '−',
    '乘': '×',
    '除': '÷',
}

# 第一层三个大按钮
primary_operation_groups = ('加减', '纯乘除', '混合')

# 下面那一排细分组合
detail_operation_groups = ('纯加', '纯减', '纯乘', '纯除', '加减乘', '加减除', '加乘', '加除', '减乘', '减除')

operation_groups = {
    '加减': ('加', '减'),
    '纯乘除': ('乘', '除'),
    '混合': ('加', '减', '乘', '除'),
    '纯加': ('加',),
    '纯减': ('减',),
    '纯乘': ('乘',),
    '纯除': ('除',),
    '加减乘': ('加', '减', '乘'),
    '加减除': ('加', '减', '除'),
    '加乘': ('加', '乘'),
    '加除': ('加', '除'),
    '减乘': ('减', '乘'),
    '减除': ('减', '除'),
}

def apply_operation(left_value, right_value, operation):
    if operation == '加':
        return left_value + right_value
    if operation == '减':
        return left_value - right_value
    if operation == '乘':
        return left_value * right_value
    if operation == '除':
        if abs(right_value) < 1e-12:
            return None
        return left_value / right_value
    return None

class search_budget_exceeded(Exception):
    pass

def search_subset(values, operations):
    # 把一组数两两合并，直到只剩一个数，看能不能正好等于目标值
    # 返回算式字符串，凑不出来返回 None
    node_counter = [0]
    def search(items):
        node_counter[0] += 1
        if node_counter[0] > search_node_budget:
            raise search_budget_exceeded()
        if len(items) == 1:
            if abs(items[0][0] - target_value) < 1e-6:
                return items[0][1]
            return None
        item_count = len(items)
        for left_index in range(item_count):
            for right_index in range(item_count):
                if left_index == right_index:
                    continue
                left_value, left_text = items[left_index]
                right_value, right_text = items[right_index]
                remaining = [items[index] for index in range(item_count) if index not in (left_index, right_index)]
                for operation in operations:
                    merged_value = apply_operation(left_value, right_value, operation)
                    if merged_value is None or abs(merged_value) > 1e6:
                        continue
                    merged_text = '(' + left_text + operation_symbols[operation] + right_text + ')'
                    result = search(remaining + [(merged_value, merged_text)])
                    if result is not None:
                        return result
        return None
    try:
        return search([(float(value), str(value)) for value in values])
    except search_budget_exceeded:
        return None

def find_solution(numbers, operations, used_min=minimum_numbers_used, used_max=maximum_numbers_used):
    # 先试所有数一起用；不够再按“任选子集”从少到多试
    if must_use_all_numbers:
        return search_subset(numbers, operations)
    number_count_now = len(numbers)
    start_size = min(used_min, number_count_now)
    end_size = min(used_max, number_count_now)
    for subset_size in range(start_size, end_size + 1):
        for indexes in itertools.combinations(range(number_count_now), subset_size):
            subset = [numbers[index] for index in indexes]
            solution = search_subset(subset, operations)
            if solution is not None:
                return solution
    return None

def build_question(difficulty_name, operation_group_name):
    # 随机生成一组数，验算能凑出 24 才收下，验不过就换一组
    config = difficulty_table[difficulty_name]
    operations = operation_groups[operation_group_name]
    for attempt in range(600):
        numbers = [random.randint(1, config['number_max']) for _ in range(config['number_count'])]
        solution = find_solution(
            numbers, operations,
            config['numbers_used_min'], config['numbers_used_max'],
        )
        if solution is not None:
            return {
                'numbers': numbers,
                'solution': solution,
                'operations': operation_group_name,
                'difficulty': difficulty_name,
            }
    raise RuntimeError('这组配置太难随机，凑不出 24：' + difficulty_name + ' / ' + operation_group_name)

def build_level(difficulty_name, operation_group_name, question_total=question_count):
    level_questions = []
    for _ in range(question_total):
        level_questions.append(build_question(difficulty_name, operation_group_name))
    return level_questions
