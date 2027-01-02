import os
import sys
import json
import time
import ctypes
import shutil
import threading
import subprocess
import importlib.util

# 不许在项目里落 __pycache__：导入任何模块都不要写 .pyc
sys.dont_write_bytecode = True

import WalkUpTools

# ========== Qt 运行库 : 内核已经把完整组件库解压了, 这里直接用 ==========
project_directory = os.path.dirname(os.path.abspath(sys.argv[0]))
temp_directory = os.path.join(project_directory, 'Temp')
temp_package_path = os.path.join(temp_directory, 'PyQt6')
kernel_package_path = os.path.join(temp_directory, 'Kernel')
package_directory = temp_package_path if os.path.isdir(temp_package_path) else kernel_package_path

# 崩溃现场记录：拖块时要是直接把解释器带崩了，crash.log 里会留下出事的调用栈
import faulthandler
crash_log_file = None
try:
    crash_log_file = open(os.path.join(temp_directory, 'crash.log'), 'a', encoding='utf-8')
    faulthandler.enable(file=crash_log_file, all_threads=True)
except Exception:
    crash_log_file = None

def use_qt_package():
    package_spec = importlib.util.spec_from_file_location('PyQt6', os.path.join(package_directory, '__init__.py'), submodule_search_locations=[package_directory])
    package_module = importlib.util.module_from_spec(package_spec)
    sys.modules['PyQt6'] = package_module
    package_spec.loader.exec_module(package_module)

# 组件库是否真的解压出来了：没有就说明没走正常的 boot → 内核 流程，弹窗说清楚再退
startup_notice_path = os.path.join(project_directory, 'Library', 'Kernel', 'startup_notice.py')

def qt_package_is_ready():
    return os.path.isfile(os.path.join(package_directory, '__init__.py'))

def load_startup_notice():
    # 提示文案跟 boot 共用 Library\Kernel\startup_notice.py 里那一份，避免两边说法不一样
    if not os.path.isfile(startup_notice_path):
        return None
    notice_spec = importlib.util.spec_from_file_location('startup_notice', startup_notice_path)
    notice_module = importlib.util.module_from_spec(notice_spec)
    notice_spec.loader.exec_module(notice_module)
    return notice_module

def show_boot_required_dialog():
    notice_module = load_startup_notice()
    if notice_module is not None:
        notice_module.show_error_dialog('启动失败：缺少 Qt 组件库', notice_module.broken_start_message)
        return
    ctypes.windll.user32.MessageBoxW(
        0,
        'Qt 组件库没有解压出来，程序无法启动。\n\n请从 Library\\Kernel\\boot.pyw 启动。',
        '启动失败：缺少 Qt 组件库',
        0x00000010 | 0x00040000,
    )

if not qt_package_is_ready():
    show_boot_required_dialog()
    sys.exit(5)

def remove_temp_packages():
    for directory in (temp_package_path, kernel_package_path):
        if not os.path.isdir(directory): continue
        try:
            shutil.rmtree(directory)
            print('[Temp/CLEAN|ED] 已删除', directory)
            continue
        except OSError: pass
        clean_code = (
            'import shutil, time\n'
            'while True:\n'
            '    try:\n'
            '        shutil.rmtree(r"' + directory + '")\n'
            '        break\n'
            '    except OSError:\n'
            '        time.sleep(0.5)\n'
        )
        subprocess.Popen([sys.executable, '-c', clean_code], creationflags=subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP, close_fds=True)
        print('[Temp/CLEAN|ED] dll 正被占用，已交给后台进程删除', directory)

use_qt_package()

import ast
import json
import random
import itertools
import traceback
from fractions import Fraction

from PyQt6.QtWidgets import *
from PyQt6.QtCore import *
from PyQt6.QtGui import *

app = QApplication(sys.argv)

# 基础资源开放 API
class assets:
    def get_icon(name):
        return WalkUpTools.file.Self_dir()+f'\\assets\\24-point\\{name}'
    def get_system_icon(name):
        return WalkUpTools.file.Self_dir()+f'\\assets\\SystemIcon\\{name}'

window_config = {
    "title":"24 点 - GW",  # GW 是 Game Window 的缩写
    "icon":{
        "title":assets.get_icon('title_icon.png'), 
        "info icon":assets.get_system_icon('WUP-McG.png')
    }, 
}

icon_paths = {
    'title': window_config['icon']['title'],
    'info': window_config['icon']['info icon'],
}

# 窗口底图：原生亚克力在无边框透明窗上按整块矩形铺、不认圆角裁剪，怎么调都会糊出一层白，
# 所以改成自己贴一张花卉底图，圆角是真的圆角、外面真的透，不再依赖系统合成
glass_background_path = os.path.join(project_directory, 'assets', '24-point', 'window_background.png')
use_acrylic_glass = False

# ========== 配置 : 出题 ==========
question_count = 10
target_value = 24

# 难度表 : number_count 是这一关给几个数（就是几个格子）, number_max 是随机数上限
# numbers_used_min / numbers_used_max 是“这关的题保证能靠几个数凑出来”的范围
# 这几个数是我先填的默认值，你想改直接改这里
# 数字个数是从 4 往上递进的：4 → 6 → 9 → 12，超过 9 就是排成更大的矩阵
difficulty_table = {
    '简单': {'number_count': 4, 'number_max': 9, 'numbers_used_min': 4, 'numbers_used_max': 4},
    '普通': {'number_count': 6, 'number_max': 13, 'numbers_used_min': 3, 'numbers_used_max': 4},
    '专业': {'number_count': 9, 'number_max': 20, 'numbers_used_min': 4, 'numbers_used_max': 4},
    '超难': {'number_count': 12, 'number_max': 30, 'numbers_used_min': 4, 'numbers_used_max': 4},
}

# 难度自检 : 光“能凑出 24”还不算过关，还得看这道解配不配这一档难度
# allow_fraction / allow_negative 是“算式中间过程”能不能出现分数 / 负数
# 简单档给 4 个数、四个必须全部用上（不留干扰项），而且只能整数、不能出负数
# reject_neutral 是“乘 1 / 除 1 / 加减 0”这种凑数运算要不要判不合格：
#   简单档四个数必须全用上，那个 1 是玩家真得用掉的，不能算凑数；有干扰项的档才拦
# require_subtraction 是简单档额外要求：能用减号的时候，解法里必须真出现一个减号，
#   否则全是一个劲往下加，简单档永远是 a+b+c+d，看不到减号和括号
# 配对不上就整组数作废，重新随机，不允许“一凑出 24 就塞进关卡”
difficulty_check_rules = {
    '简单': {'allow_fraction': False, 'allow_negative': False, 'reject_neutral': False, 'require_subtraction': True},
    '普通': {'allow_fraction': False, 'allow_negative': True, 'reject_neutral': True, 'require_subtraction': False},
    '专业': {'allow_fraction': True, 'allow_negative': True, 'reject_neutral': True, 'require_subtraction': False},
    '超难': {'allow_fraction': True, 'allow_negative': True, 'reject_neutral': True, 'require_subtraction': False},
}

# 这一题有几个数字就排几列：4 个排 2×2，6 到 9 个排 3 列，再多就排 4 列的矩阵
def number_grid_column_count(number_count):
    if number_count <= 4:
        return 2
    if number_count <= 9:
        return 3
    return 4

# 验算规则 : False 表示“从这些数里任选若干凑出 24 就算可解”
must_use_all_numbers = False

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

# ========== 配置 : 窗口 ==========
select_window_width = 820
select_window_height = 620
# 生成关卡那一屏比选择屏稍微大一点就够，不再撑满大半块屏幕
expanded_window_width = 653
expanded_window_height = 463
game_window_width = 900
game_window_height = 720
generating_icon_size = 140

# 判题结果那一屏：整页向右弹走 → 绿勾 / 红叉 + 一句结论 → 向左滑走 → 题目再从左边滑回来
feedback_icon_size = 148
feedback_hold_ms = 900
feedback_slide_offset = 240

# 出题交给后台线程，结果走 Temp 里两个中转文件回给界面：
#   level_state.json 只放状态（running / done / failed + 已出几题），topic 文件放题目本体
# 界面只读文件、不碰线程里的任何东西，所以进度条一点都不会被生成卡住
question_generate_thread_budget_ms = 180
# 出一题之后歇半秒，再出下一题
question_generate_gap_ms = 500
question_generate_total_limit_ms = 45000
state_poll_interval_ms = 120
level_state_path = os.path.join(temp_directory, 'level_state.json')
level_topic_path = os.path.join(temp_directory, 'level_topic.json')

def write_json_atomic(target_path, payload):
    # 先写临时文件再整体换名：界面哪怕正好在读，也不会读到写了一半的半个 JSON
    writing_path = target_path + '.writing'
    try:
        with open(writing_path, 'w', encoding='utf-8') as target_file:
            json.dump(payload, target_file, ensure_ascii=False)
        os.replace(writing_path, target_path)
    except OSError:
        print('[Level/STATE|ED] 写文件失败', target_path)

def read_json_file(target_path):
    try:
        with open(target_path, 'r', encoding='utf-8') as target_file:
            return json.load(target_file)
    except (OSError, ValueError):
        return None

def clear_level_transfer_files():
    for target_path in (level_state_path, level_topic_path, level_state_path + '.writing', level_topic_path + '.writing'):
        try:
            os.remove(target_path)
        except OSError:
            continue

class question_generation_thread(threading.Thread):
    # 后台只干一件事：随机出题 → 验算 → 难度自检，出一道就刷一次 state，全出完写 topic 再标 done
    def __init__(self, difficulty_name, operation_group_name, total_count, total_limit_ms):
        super().__init__(daemon=True)
        self.difficulty_name = difficulty_name
        self.operation_group_name = operation_group_name
        self.total_count = total_count
        self.total_limit_ms = total_limit_ms
        self.stop_requested = False

    def wait_before_next_question(self):
        # 半秒等待要能随时被打断，不然关窗之后线程还干等着
        waited_ms = 0
        while waited_ms < question_generate_gap_ms:
            if self.stop_requested:
                return False
            time.sleep(0.05)
            waited_ms += 50
        return not self.stop_requested

    def run(self):
        questions = []
        start_clock = time.perf_counter()
        write_json_atomic(level_topic_path, {
            'difficulty': self.difficulty_name,
            'operations': self.operation_group_name,
            'questions': questions,
        })
        write_json_atomic(level_state_path, {
            'status': 'running', 'done': 0, 'total': self.total_count, 'message': '',
        })
        while len(questions) < self.total_count:
            if self.stop_requested:
                write_json_atomic(level_state_path, {
                    'status': 'stopped', 'done': len(questions), 'total': self.total_count, 'message': '',
                })
                print('[Level/THREAD|ED] 中途被叫停，已出', len(questions), '题')
                return
            question = build_question(self.difficulty_name, self.operation_group_name,
                                      time_budget_ms=question_generate_thread_budget_ms)
            if question is not None:
                questions.append(question)
                write_json_atomic(level_topic_path, {
                    'difficulty': self.difficulty_name,
                    'operations': self.operation_group_name,
                    'questions': questions,
                })
                write_json_atomic(level_state_path, {
                    'status': 'running', 'done': len(questions), 'total': self.total_count, 'message': '',
                })
                # 出一道歇半秒再出下一道：进度条上能看清一题一题往上跳，也不会一股脑刷完
                if len(questions) < self.total_count and not self.wait_before_next_question():
                    write_json_atomic(level_state_path, {
                        'status': 'stopped', 'done': len(questions), 'total': self.total_count, 'message': '',
                    })
                    print('[Level/THREAD|ED] 等下一题的间隙被叫停，已出', len(questions), '题')
                    return
                continue
            if (time.perf_counter() - start_clock) * 1000 > self.total_limit_ms:
                write_json_atomic(level_state_path, {
                    'status': 'failed', 'done': len(questions), 'total': self.total_count,
                    'message': '这组配置太难随机，换个运算组合试试',
                })
                print('[Level/THREAD|ED] 生成失败: 这组配置太难随机', self.difficulty_name, self.operation_group_name)
                return
        write_json_atomic(level_state_path, {
            'status': 'done', 'done': len(questions), 'total': self.total_count, 'message': '',
        })
        print('[Level/THREAD|ED] 关卡生成完成，共', len(questions), '题')

main_chip_height = 52
difficulty_chip_width = 160
main_chip_width = 200
detail_chip_width = 132
detail_chip_height = 44

number_tile_width = 150
number_tile_height = 62
number_tile_gap = 12
operator_tile_width = 88
operator_tile_height = 52
operator_tile_gap = 10

# 每题给五分钟，答不完就强制下一题
question_time_limit = 300.0
token_mime_type = 'application/x-mcg-token'

# ========== 启动参数 : 从 sys.argv 里读，方便测试的时候直接传参 ==========
# 例子：pythonw 24-point.pyw --difficulty=专业 --operations=混合 --questions=5 --offscreen --autotest
command_line_options = {}
for command_line_argument in sys.argv[1:]:
    if not command_line_argument.startswith('--'):
        continue
    option_name, _, option_value = command_line_argument[2:].partition('=')
    command_line_options[option_name] = option_value if option_value else '1'

default_difficulty_name = command_line_options.get('difficulty', '简单')
default_operation_name = command_line_options.get('operations', '加减')
if default_difficulty_name not in difficulty_table:
    default_difficulty_name = '简单'
if default_operation_name not in operation_groups:
    default_operation_name = '加减'
if 'questions' in command_line_options:
    question_count = max(1, int(command_line_options['questions']))
if 'time-limit' in command_line_options:
    question_time_limit = float(command_line_options['time-limit'])
window_offscreen = 'offscreen' in command_line_options
autotest_running = 'autotest' in command_line_options
if 'autotest-timeout' in command_line_options and 'time-limit' not in command_line_options:
    # 超时自检必须用短时限，不然两分钟根本等不到超时
    question_time_limit = 2.0

# ========== 出题与验算 ==========
class search_budget_exceeded(Exception):
    pass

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

def search_subset(values, operations):
    # 把一组数两两合并，直到只剩一个数，看能不能正好等于 24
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

def find_solution(numbers, operations, used_min, used_max):
    # 运算顺序每次打乱：不然搜索永远先把加法试完，出题目全是 a+b+c+d 的纯加题
    operations_order = list(operations)
    random.shuffle(operations_order)
    if must_use_all_numbers:
        return search_subset(numbers, operations_order)
    number_count_now = len(numbers)
    start_size = min(used_min, number_count_now)
    end_size = min(used_max, number_count_now)
    for subset_size in range(start_size, end_size + 1):
        for indexes in itertools.combinations(range(number_count_now), subset_size):
            subset = [numbers[index] for index in indexes]
            solution = search_subset(subset, operations_order)
            if solution is not None:
                return solution
    return None

def check_solution_difficulty(solution_text, difficulty_name):
    # 把验算出来的解法再过一遍难度这一关：按该档规则看中间过程允不允许分数 / 负数
    # 合格就把这道解实际用到的数字交回来，不合格（含最后不等于 24）返回 None
    rules = difficulty_check_rules[difficulty_name]

    class difficulty_unfit(Exception):
        pass

    normalized = solution_text.replace('×', '*').replace('÷', '/').replace('−', '-')
    try:
        solution_tree = ast.parse(normalized, mode='eval')
    except SyntaxError:
        return None
    used_values = []

    def walk(node):
        if isinstance(node, ast.Constant) and isinstance(node.value, int):
            used_values.append(node.value)
            return Fraction(node.value)
        if isinstance(node, ast.BinOp):
            left_value = walk(node.left)
            right_value = walk(node.right)
            if isinstance(node.op, ast.Add):
                result = left_value + right_value
            elif isinstance(node.op, ast.Sub):
                result = left_value - right_value
            elif isinstance(node.op, ast.Mult):
                result = left_value * right_value
            elif isinstance(node.op, ast.Div):
                if right_value == 0:
                    raise difficulty_unfit('除数是 0')
                result = left_value / right_value
            else:
                raise difficulty_unfit('不认识的运算')
            if not rules['allow_fraction'] and result.denominator != 1:
                raise difficulty_unfit('中间出了分数')
            if not rules['allow_negative'] and result < 0:
                raise difficulty_unfit('中间出了负数')
            # 凑数用的无效运算也不要：乘 1、除 1、加减 0 都算这道解不合格
            if rules['reject_neutral']:
                if isinstance(node.op, ast.Mult) and (left_value == 1 or right_value == 1):
                    raise difficulty_unfit('乘 1 凑数')
                if isinstance(node.op, ast.Div) and right_value == 1:
                    raise difficulty_unfit('除 1 凑数')
                if isinstance(node.op, (ast.Add, ast.Sub)) and (left_value == 0 or right_value == 0):
                    raise difficulty_unfit('加减 0 凑数')
            return result
        raise difficulty_unfit('算式看不懂')

    try:
        final_value = walk(solution_tree.body)
    except difficulty_unfit:
        return None
    if final_value != Fraction(target_value):
        return None
    return used_values

def verify_question_difficulty(numbers, solution, difficulty_name, operation_group_name):
    # 这一组数 + 这道解，到底配不配当前难度：用到的个数要在范围内，且必须是用上面发给玩家的那些数
    config = difficulty_table[difficulty_name]
    rules = difficulty_check_rules[difficulty_name]
    used_values = check_solution_difficulty(solution, difficulty_name)
    if used_values is None:
        return False
    if len(used_values) < config['numbers_used_min'] or len(used_values) > config['numbers_used_max']:
        return False
    # 这档的运算里有减号时，简单档要求解法里真用上减号，不然会全是纯加题
    if rules.get('require_subtraction') and '减' in operation_groups[operation_group_name]:
        if '−' not in solution:
            return False
    remaining_numbers = list(numbers)
    for used_value in used_values:
        if used_value in remaining_numbers:
            remaining_numbers.remove(used_value)
        else:
            return False
    return True

def build_question(difficulty_name, operation_group_name, time_budget_ms=None):
    # 随机生成一组数 → 验算能不能凑出 24 → 再验一遍这题配不配当前难度
    # 两道关都过了才收下，任何一道没过就换一组数重来（不允许“凑出 24 就直接塞进关卡”）
    # time_budget_ms 给了就干到这个时间点先收手返回 None，交由下一拍接着随机，界面不卡
    config = difficulty_table[difficulty_name]
    operations = operation_groups[operation_group_name]
    rejected_by_difficulty = 0
    search_clock = QElapsedTimer()
    search_clock.start()
    while True:
        if time_budget_ms is not None and search_clock.elapsed() >= time_budget_ms:
            return None
        numbers = [random.randint(1, config['number_max']) for _ in range(config['number_count'])]
        # 1 最多出现一个，不然会出 (1×1) 这种纯粹凑数的题
        if numbers.count(1) > 1:
            continue
        solution = find_solution(numbers, operations, config['numbers_used_min'], config['numbers_used_max'])
        if solution is None:
            continue
        if not verify_question_difficulty(numbers, solution, difficulty_name, operation_group_name):
            rejected_by_difficulty += 1
            continue
        return {
            'numbers': numbers,
            'solution': solution,
            'operations': operation_group_name,
            'difficulty': difficulty_name,
            'rejected_by_difficulty': rejected_by_difficulty,
        }

# ========== 算式求值 ==========
class expression_error(Exception):
    pass

def evaluate_node(node, used_values):
    if isinstance(node, ast.Constant) and isinstance(node.value, int):
        used_values.append(node.value)
        return Fraction(node.value)
    if isinstance(node, ast.BinOp):
        left_value = evaluate_node(node.left, used_values)
        right_value = evaluate_node(node.right, used_values)
        if isinstance(node.op, ast.Add):
            return left_value + right_value
        if isinstance(node.op, ast.Sub):
            return left_value - right_value
        if isinstance(node.op, ast.Mult):
            return left_value * right_value
        if isinstance(node.op, ast.Div):
            if right_value == 0:
                raise expression_error('除数不能是 0')
            return left_value / right_value
        raise expression_error('不认识这个运算')
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
        return -evaluate_node(node.operand, used_values)
    raise expression_error('算式看不懂')

def evaluate_expression(expression_text):
    normalized = expression_text.replace('×', '*').replace('÷', '/').replace('−', '-')
    try:
        tree = ast.parse(normalized, mode='eval')
    except SyntaxError:
        raise expression_error('算式还没摆好')
    used_values = []
    value = evaluate_node(tree.body, used_values)
    return value, used_values

# ========== 液态玻璃 : 原生模糊 + 底座 ==========
glass_debug_path = os.path.join(temp_directory, 'glass_debug.log')

def write_glass_debug(text):
    try:
        with open(glass_debug_path, 'a', encoding='utf-8') as debug_file:
            debug_file.write(text + '\n')
    except OSError:
        pass

# 窗口本身就是那块玻璃，外面一圈留白必须为 0：
# 原生亚克力模糊是按整个窗口矩形铺的，不认 SetWindowRgn，留出边距就会变成一圈奶白底
panel_margin = 0
panel_radius = 28

def make_font(pixel_size, bold=False):
    font = QFont('Microsoft YaHei UI')
    font.setPixelSize(pixel_size)
    if bold:
        font.setWeight(QFont.Weight.DemiBold)
    return font

def blur_pixmap(source_pixmap, target_width, target_height, shrink_factor=8):
    # 备用的软件模糊：万一系统原生模糊挂不上，才用它兜底
    if source_pixmap is None or source_pixmap.isNull():
        return None
    if target_width < 2 or target_height < 2:
        return None
    small_pixmap = source_pixmap.scaled(
        max(1, int(target_width / shrink_factor)), max(1, int(target_height / shrink_factor)),
        Qt.AspectRatioMode.IgnoreAspectRatio,
        Qt.TransformationMode.SmoothTransformation,
    )
    return small_pixmap.scaled(
        target_width, target_height,
        Qt.AspectRatioMode.IgnoreAspectRatio,
        Qt.TransformationMode.SmoothTransformation,
    )

class accent_policy(ctypes.Structure):
    _fields_ = [
        ('accent_state', ctypes.c_int),
        ('accent_flags', ctypes.c_int),
        ('gradient_color', ctypes.c_uint),
        ('animation_id', ctypes.c_int),
    ]

class window_composition_attribute_data(ctypes.Structure):
    _fields_ = [
        ('attribute', ctypes.c_uint),
        ('data', ctypes.c_void_p),
        ('size_of_data', ctypes.c_size_t),
    ]

accent_enable_acrylic_blur = 4
accent_enable_blur_behind = 3
window_composition_attribute_accent_policy = 19

def enable_native_blur(window_handle, tint_color=0x33F4F8FF):
    # 交给 DWM / 显卡合成器去做真正的背景模糊，而不是我们抓屏自己糊
    user32 = ctypes.windll.user32
    set_composition_attribute = getattr(user32, 'SetWindowCompositionAttribute', None)
    if set_composition_attribute is None:
        return False
    set_composition_attribute.argtypes = [ctypes.c_void_p, ctypes.POINTER(window_composition_attribute_data)]
    set_composition_attribute.restype = ctypes.c_int
    for accent_state in (accent_enable_acrylic_blur, accent_enable_blur_behind):
        accent = accent_policy(accent_state, 2, tint_color, 0)
        data = window_composition_attribute_data(
            window_composition_attribute_accent_policy,
            ctypes.cast(ctypes.pointer(accent), ctypes.c_void_p),
            ctypes.sizeof(accent),
        )
        if set_composition_attribute(ctypes.c_void_p(int(window_handle)), ctypes.byref(data)):
            return True
    return False

def prepare_scaled_background(source_pixmap, target_width, target_height):
    # 把底图按“铺满裁切”一次性做成正好目标尺寸的一张图，动画期间直接贴，不再逐帧缩放
    if source_pixmap is None or source_pixmap.isNull():
        return None
    target_width = max(1, int(target_width))
    target_height = max(1, int(target_height))
    scale_ratio = max(target_width / source_pixmap.width(), target_height / source_pixmap.height())
    scaled_pixmap = source_pixmap.scaled(
        max(1, int(source_pixmap.width() * scale_ratio)),
        max(1, int(source_pixmap.height() * scale_ratio)),
        Qt.AspectRatioMode.IgnoreAspectRatio,
        Qt.TransformationMode.SmoothTransformation,
    )
    offset_x = max(0, (scaled_pixmap.width() - target_width) // 2)
    offset_y = max(0, (scaled_pixmap.height() - target_height) // 2)
    return scaled_pixmap.copy(offset_x, offset_y, target_width, target_height)

class glass_window_base(QWidget):
    # 无边框圆角窗 : 上方画玻璃，原生模糊挂在窗口句柄上
    def __init__(self, title_text, icon_pixmap=None):
        super().__init__()
        self.native_blur_active = False
        self.background_snapshot = None
        self.window_drag_offset = None
        self.closing = False
        self.glass_background_pixmap = None
        self.background_cache_key = None
        self.background_cache_pixmap = None
        if not use_acrylic_glass and os.path.isfile(glass_background_path):
            loaded_pixmap = QPixmap(glass_background_path)
            self.glass_background_pixmap = None if loaded_pixmap.isNull() else loaded_pixmap
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.Window)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setWindowTitle(title_text)
        if icon_pixmap is not None:
            self.setWindowIcon(QIcon(icon_pixmap))

    def panel_rect(self):
        return self.rect().adjusted(panel_margin, panel_margin, -panel_margin, -panel_margin)

    def scaled_background_pixmap(self, target_width, target_height):
        # 底图按目标尺寸缓存一份，尺寸没变就直接复用，动画时每帧都省掉一次重缩放
        cache_key = (int(target_width), int(target_height))
        if self.background_cache_key == cache_key and self.background_cache_pixmap is not None:
            return self.background_cache_pixmap
        self.background_cache_pixmap = prepare_scaled_background(self.glass_background_pixmap, target_width, target_height)
        self.background_cache_key = cache_key
        if self.background_cache_pixmap is None:
            return QPixmap(max(1, int(target_width)), max(1, int(target_height)))
        return self.background_cache_pixmap

    def center_on_screen(self):
        screen = self.screen()
        if screen is None:
            return
        frame = self.frameGeometry()
        frame.moveCenter(screen.availableGeometry().center())
        self.move(frame.topLeft())

    def place_window(self):
        # 正常情况摆屏幕中间；传了 --offscreen 就挪到屏幕外面去，测试的时候不占桌面
        self.center_on_screen()
        if window_offscreen:
            screen = self.screen()
            if screen is None:
                return
            available = screen.availableGeometry()
            self.move(available.right() + 240, available.top() + 40)

    def refresh_background_snapshot(self):
        if self.native_blur_active:
            return
        screen = self.screen()
        if screen is None:
            self.background_snapshot = None
            return
        top_left = self.mapToGlobal(QPoint(0, 0))
        grabbed = screen.grabWindow(0, top_left.x(), top_left.y(), max(1, self.width()), max(1, self.height()))
        self.background_snapshot = None if grabbed.isNull() else grabbed

    def attach_native_blur(self):
        if not use_acrylic_glass:
            self.native_blur_active = False
            write_glass_debug(
                '底图模式=' + ('有图' if self.glass_background_pixmap is not None else '没读到图') +
                ' 窗口尺寸=' + str(self.width()) + 'x' + str(self.height()) +
                ' DPR=' + str(self.devicePixelRatioF())
            )
            return
        window_handle = int(self.winId())
        self.native_blur_active = enable_native_blur(window_handle)
        # 记一笔：玻璃到底用了哪条路（原生亚克力 / 兜底自己糊 / 兜底纯色），排查白底时看这个
        write_glass_debug(
            '原生模糊=' + str(self.native_blur_active) +
            ' 窗口尺寸=' + str(self.width()) + 'x' + str(self.height()) +
            ' 背景快照=' + ('有' if self.background_snapshot is not None else '无') +
            ' DPR=' + str(self.devicePixelRatioF())
        )

    def apply_window_region(self):
        # 只保留圆角玻璃那一块露出来，窗口其余地方彻底透明：
        # 这样原生模糊也糊不到外面，不会在玻璃背后留一圈白
        # 注意：SetWindowRgn 吃的是物理像素，Qt 给的是逻辑坐标，DPR 1.25 下必须换算，否则会裁掉半个窗口、边上留白
        if self.isMinimized() or self.width() < 2 or self.height() < 2:
            return
        panel_rect = self.panel_rect()
        device_ratio = self.devicePixelRatioF()
        left = int(round(panel_rect.x() * device_ratio))
        top = int(round(panel_rect.y() * device_ratio))
        right = int(round((panel_rect.x() + panel_rect.width()) * device_ratio))
        bottom = int(round((panel_rect.y() + panel_rect.height()) * device_ratio))
        corner_radius = max(2, int(round(panel_radius * 2 * device_ratio)))
        region_handle = ctypes.windll.gdi32.CreateRoundRectRgn(
            left, top, right + 1, bottom + 1, corner_radius, corner_radius,
        )
        ctypes.windll.user32.SetWindowRgn(ctypes.c_void_p(int(self.winId())), region_handle, True)

    def showEvent(self, event):
        super().showEvent(event)
        self.apply_window_region()
        QTimer.singleShot(0, self.attach_native_blur)
        QTimer.singleShot(0, self.apply_window_region)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self.isVisible():
            self.apply_window_region()

    def capture_background(self):
        # 趁窗口还没显示的时候抓一次桌面，抓到的就是真正的背景
        # 显示之后再抓会把自己画的东西也抓进去，翻页时会留残影
        self.refresh_background_snapshot()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        panel_rect = QRectF(self.panel_rect())
        glass_path = QPainterPath()
        glass_path.addRoundedRect(panel_rect, panel_radius, panel_radius)

        painter.setPen(Qt.PenStyle.NoPen)
        if panel_margin > 0:
            # 只有窗口外面留了边距才需要自己画投影；留白为 0 时投影会被窗口裁掉，白费
            for layer in range(14):
                spread = 3.0 + layer * 1.8
                layer_alpha = int(30 * (1.0 - layer / 14.0))
                painter.setBrush(QColor(12, 22, 44, layer_alpha))
                shadow_rect = panel_rect.adjusted(-spread, -spread + 5.0, spread, spread + 8.0)
                painter.drawRoundedRect(shadow_rect, panel_radius + spread, panel_radius + spread)

        painter.setClipPath(glass_path)
        if self.glass_background_pixmap is not None:
            # 贴底图：按“铺满裁切”缩放，保证不变形、不留空
            # 缩放很贵（原图 1773x1330），所以按目标尺寸缓存一份，动画期间每帧直接贴缓存
            target_width = max(1, int(panel_rect.width()))
            target_height = max(1, int(panel_rect.height()))
            cached_background = self.scaled_background_pixmap(target_width, target_height)
            painter.drawPixmap(int(panel_rect.x()), int(panel_rect.y()), cached_background)
            # 底图上再压一层薄乳白，字压在上面才看得清
            painter.fillPath(glass_path, QColor(255, 255, 255, 118))
            paint_mode = '花卉底图'
        elif self.native_blur_active:
            # 原生模糊已经在窗后面糊好了，这里只补一层极薄的乳白和方向光，保持透
            painter.fillPath(glass_path, QColor(255, 255, 255, 6))
            paint_mode = '原生亚克力'
        else:
            blurred = blur_pixmap(self.background_snapshot, int(panel_rect.width()), int(panel_rect.height()), 12)
            if blurred is not None:
                painter.drawPixmap(
                    int(panel_rect.x()), int(panel_rect.y()),
                    int(panel_rect.width()), int(panel_rect.height()),
                    blurred,
                )
                paint_mode = '自己糊的快照'
            else:
                # 连快照都没有就只铺一层薄乳白，绝对不能铺不透明底色，不然整扇窗看着就是一坨白
                painter.fillRect(panel_rect, QColor(255, 255, 255, 60))
                paint_mode = '什么底都没有只剩薄乳白'
            painter.fillPath(glass_path, QColor(255, 255, 255, 40))
        if not getattr(self, 'glass_paint_logged', False):
            self.glass_paint_logged = True
            write_glass_debug('玻璃实际画法=' + paint_mode)

        sheen = QLinearGradient(panel_rect.left(), panel_rect.top(), panel_rect.right(), panel_rect.bottom())
        sheen.setColorAt(0.0, QColor(255, 255, 255, 34))
        sheen.setColorAt(0.40, QColor(255, 255, 255, 5))
        sheen.setColorAt(1.0, QColor(196, 220, 255, 18))
        painter.fillPath(glass_path, sheen)

        bubble = QRadialGradient(
            panel_rect.left() + panel_rect.width() * 0.2,
            panel_rect.top() + panel_rect.height() * 0.08,
            panel_rect.width() * 0.44,
        )
        bubble.setColorAt(0.0, QColor(255, 255, 255, 18))
        bubble.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.fillPath(glass_path, bubble)

        painter.setClipping(False)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QColor(255, 255, 255, 210), 1.6))
        painter.drawPath(glass_path)
        inner_path = QPainterPath()
        inner_path.addRoundedRect(panel_rect.adjusted(6.0, 6.0, -6.0, -6.0), panel_radius - 6.0, panel_radius - 6.0)
        painter.setPen(QPen(QColor(255, 255, 255, 100), 1.0))
        painter.drawPath(inner_path)

    def mousePressEvent(self, event):
        # 窗口不许拖动：按下不再记拖动偏移，位置由 place_window 定死
        self.window_drag_offset = None
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        # 窗口不许拖动：这里不做 move，交给控件自己的拖拽逻辑
        self.window_drag_offset = None
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        self.window_drag_offset = None
        super().mouseReleaseEvent(event)

    def fade_out_and_close(self):
        # 点 × 或者按 ESC 的时候先整窗淡出，再真的关掉，不要一下子消失
        if getattr(self, 'closing_with_fade', False):
            return
        self.closing_with_fade = True
        self.fade_out_animation = QPropertyAnimation(self, b'windowOpacity', self)
        self.fade_out_animation.setDuration(200)
        self.fade_out_animation.setStartValue(self.windowOpacity())
        self.fade_out_animation.setEndValue(0.0)
        self.fade_out_animation.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.fade_out_animation.finished.connect(self.close)
        self.fade_out_animation.start()

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Escape:
            self.fade_out_and_close()
            return
        super().keyPressEvent(event)

class window_region_rect(ctypes.Structure):
    _fields_ = [
        ('left', ctypes.c_long),
        ('top', ctypes.c_long),
        ('right', ctypes.c_long),
        ('bottom', ctypes.c_long),
    ]

def read_window_region_box(widget):
    # 自检用：把系统给这个窗口设的裁剪区域读回来，确认它跟窗口的物理像素大小对得上
    window_handle = ctypes.c_void_p(int(widget.winId()))
    region_handle = ctypes.windll.gdi32.CreateRectRgn(0, 0, 0, 0)
    region_type = ctypes.windll.user32.GetWindowRgn(window_handle, region_handle)
    if region_type == 0:
        ctypes.windll.gdi32.DeleteObject(region_handle)
        return None
    box = window_region_rect()
    ctypes.windll.gdi32.GetRgnBox(region_handle, ctypes.byref(box))
    ctypes.windll.gdi32.DeleteObject(region_handle)
    return box

def describe_window_region(widget):
    box = read_window_region_box(widget)
    device_ratio = widget.devicePixelRatioF()
    physical_width = int(round(widget.width() * device_ratio))
    physical_height = int(round(widget.height() * device_ratio))
    if box is None:
        return '[区域] 没设上裁剪区域，窗口 ' + str(physical_width) + ' x ' + str(physical_height) + ' 物理像素'
    return (
        '[区域] 裁剪区域 ' + str(box.left) + ',' + str(box.top) + ' → ' + str(box.right) + ',' + str(box.bottom) +
        '，窗口 ' + str(physical_width) + ' x ' + str(physical_height) + ' 物理像素（DPR ' + str(device_ratio) + '）'
    )

# ========== 液态玻璃 : 控件 ==========
chip_radius = 16
text_dark = QColor(22, 33, 51)
accent_light = QColor(74, 140, 255)
accent_deep = QColor(52, 110, 226)

def blend_color(start_color, end_color, progress):
    progress = max(0.0, min(1.0, progress))
    return QColor(
        int(start_color.red() + (end_color.red() - start_color.red()) * progress),
        int(start_color.green() + (end_color.green() - start_color.green()) * progress),
        int(start_color.blue() + (end_color.blue() - start_color.blue()) * progress),
        int(start_color.alpha() + (end_color.alpha() - start_color.alpha()) * progress),
    )

def paint_glass_face(painter, face_rect, selection_progress, hover_progress, radius):
    # 玻璃面：常态是乳白，选中时慢慢渐变到蓝色，不是啪一下换色
    path = QPainterPath()
    path.addRoundedRect(face_rect, radius, radius)
    painter.save()
    painter.setClipPath(path)
    if selection_progress < 0.999:
        normal_gradient = QLinearGradient(0.0, face_rect.top(), 0.0, face_rect.bottom())
        normal_gradient.setColorAt(0.0, QColor(255, 255, 255, int(150 + 60 * hover_progress)))
        normal_gradient.setColorAt(1.0, QColor(255, 255, 255, int(88 + 70 * hover_progress)))
        painter.setOpacity(1.0 - selection_progress)
        painter.fillPath(path, normal_gradient)
        painter.setOpacity(1.0)
    if selection_progress > 0.001:
        selected_gradient = QLinearGradient(0.0, face_rect.top(), 0.0, face_rect.bottom())
        selected_gradient.setColorAt(0.0, accent_light)
        selected_gradient.setColorAt(1.0, accent_deep)
        painter.setOpacity(selection_progress)
        painter.fillPath(path, selected_gradient)
        glow = QRadialGradient(face_rect.center().x(), face_rect.bottom(), face_rect.width() * 0.9)
        glow.setColorAt(0.0, QColor(120, 178, 255, 80))
        glow.setColorAt(1.0, QColor(120, 178, 255, 0))
        painter.fillPath(path, glow)
        painter.setOpacity(1.0)
    painter.setClipping(False)
    normal_border = QColor(255, 255, 255, int(170 + 60 * hover_progress))
    border_color = blend_color(normal_border, QColor(255, 255, 255, 240), selection_progress)
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.setPen(QPen(border_color, 1.4))
    painter.drawPath(path)
    highlight_path = QPainterPath()
    highlight_path.addRoundedRect(
        face_rect.x() + 6.0, face_rect.y() + 4.0,
        face_rect.width() - 12.0, face_rect.height() * 0.42,
        radius * 0.7, radius * 0.7,
    )
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor(255, 255, 255, int(60 - 14 * selection_progress)))
    painter.drawPath(highlight_path)
    painter.restore()

def warm_up_animation_cache():
    # 开头先热一遍：字体栅格化、底图缩放、透明效果层、属性动画的首次开销全花在这里，
    # 免得进关卡后第一段滑动动画卡一下（这段耗时就是启动时的等待）
    warm_clock = QElapsedTimer()
    warm_clock.start()
    warmed_text = '0123456789+-×÷()剩余秒目标请选择模式更多组合开始生成答对超时用时'
    for pixel_size in (13, 14, 15, 17, 18, 20, 22, 24, 26, 34):
        for is_bold in (False, True):
            QFontMetrics(make_font(pixel_size, is_bold)).horizontalAdvance(warmed_text)
    if os.path.isfile(glass_background_path):
        source_pixmap = QPixmap(glass_background_path)
        if not source_pixmap.isNull():
            # 三个窗口尺寸的底图都在开头缩放好（含放大后的生成页，省得扩窗那一下卡）
            prepare_scaled_background(source_pixmap, select_window_width, select_window_height)
            prepare_scaled_background(source_pixmap, expanded_window_width, expanded_window_height)
            prepare_scaled_background(source_pixmap, game_window_width, game_window_height)
    # 玻璃面先画一次，把画笔 / 圆角路径 / 渐变的首次开销算掉
    warm_pixmap = QPixmap(240, 120)
    warm_pixmap.fill(Qt.GlobalColor.transparent)
    warm_painter = QPainter(warm_pixmap)
    warm_painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    paint_glass_face(warm_painter, QRectF(1.0, 1.0, 238.0, 118.0), 0.5, 0.5, chip_radius)
    warm_painter.end()
    # 动画机器热一趟：隐藏控件 + 透明效果层 + 真跑一次属性动画
    warm_widget = QWidget()
    warm_widget.resize(80, 40)
    warm_effect = QGraphicsOpacityEffect(warm_widget)
    warm_effect.setOpacity(0.0)
    warm_widget.setGraphicsEffect(warm_effect)
    warm_animation = QPropertyAnimation(warm_effect, b'opacity', warm_widget)
    warm_animation.setDuration(60)
    warm_animation.setStartValue(0.0)
    warm_animation.setEndValue(1.0)
    warm_animation.start()
    while warm_animation.state() == QAbstractAnimation.State.Running and warm_clock.elapsed() < 900:
        app.processEvents(QEventLoop.ProcessEventsFlag.AllEvents, 5)
    warm_widget.deleteLater()
    write_glass_debug('预热动画缓存耗时=%.0f ms' % warm_clock.elapsed())

warm_up_animation_cache()

class glass_chip(QWidget):
    # 液态玻璃按钮 : 悬停渐亮，选中的时候颜色慢慢渐变过去
    def __init__(self, text, parent=None, pixel_size=16, bold=True):
        super().__init__(parent)
        self.text = text
        self.selected = False
        self.hover_progress = 0.0
        self.selection_progress = 0.0
        self.pressed = False
        self.click_callback = None
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFont(make_font(pixel_size, bold))

        self.hover_animation = QVariantAnimation(self)
        self.hover_animation.setDuration(180)
        self.hover_animation.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.hover_animation.valueChanged.connect(self.update_hover_progress)

        self.selection_animation = QVariantAnimation(self)
        self.selection_animation.setDuration(240)
        self.selection_animation.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.selection_animation.valueChanged.connect(self.update_selection_progress)

    def set_click_callback(self, callback):
        self.click_callback = callback

    def set_selected(self, selected, animated=True):
        self.selected = selected
        target_value = 1.0 if selected else 0.0
        if not animated:
            self.selection_progress = target_value
            self.update()
            return
        self.selection_animation.stop()
        self.selection_animation.setStartValue(self.selection_progress)
        self.selection_animation.setEndValue(target_value)
        self.selection_animation.start()

    def update_hover_progress(self, value):
        self.hover_progress = float(value)
        self.update()

    def update_selection_progress(self, value):
        self.selection_progress = float(value)
        self.update()

    def enterEvent(self, event):
        self.hover_animation.stop()
        self.hover_animation.setStartValue(self.hover_progress)
        self.hover_animation.setEndValue(1.0)
        self.hover_animation.start()
        super().enterEvent(event)

    def leaveEvent(self, event):
        self.hover_animation.stop()
        self.hover_animation.setStartValue(self.hover_progress)
        self.hover_animation.setEndValue(0.0)
        self.hover_animation.start()
        super().leaveEvent(event)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.pressed = True
            self.update()
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and self.pressed:
            self.pressed = False
            self.update()
            if self.rect().contains(event.position().toPoint()) and self.click_callback is not None:
                self.click_callback(self.text)
            return
        super().mouseReleaseEvent(event)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        face_rect = QRectF(self.rect().adjusted(1, 1, -1, -1))
        paint_glass_face(painter, face_rect, self.selection_progress, self.hover_progress, chip_radius)
        painter.setFont(self.font())
        painter.setPen(blend_color(text_dark, QColor(255, 255, 255), self.selection_progress))
        painter.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, self.text)
        if self.pressed:
            pressed_path = QPainterPath()
            pressed_path.addRoundedRect(face_rect, chip_radius, chip_radius)
            painter.setBrush(QColor(255, 255, 255, 46))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.drawPath(pressed_path)

class glass_title_label(QLabel):
    def __init__(self, text, parent=None, pixel_size=26):
        super().__init__(text, parent)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setFont(make_font(pixel_size, True))

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setFont(self.font())
        painter.setPen(QColor(255, 255, 255, 150))
        painter.drawText(self.rect().translated(0, 1), Qt.AlignmentFlag.AlignCenter, self.text())
        painter.setPen(QColor(26, 42, 74))
        painter.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, self.text())

class caption_label(QLabel):
    def __init__(self, text, parent=None):
        super().__init__(text, parent)
        self.setFont(make_font(13, True))
        self.setStyleSheet('color: rgba(46, 62, 88, 190); background: transparent;')

class thin_time_bar(QWidget):
    # 细条形状的倒计时
    def __init__(self, parent=None):
        super().__init__(parent)
        self.remaining_ratio = 1.0

    def set_remaining_ratio(self, ratio):
        self.remaining_ratio = max(0.0, min(1.0, ratio))
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        radius = self.height() / 2.0
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(90, 120, 170, 55))
        painter.drawRoundedRect(QRectF(self.rect()), radius, radius)
        width = self.width() * self.remaining_ratio
        if width <= 0.5:
            return
        if self.remaining_ratio > 0.34:
            color = QColor(120, 190, 255)
        else:
            color = QColor(255, 132, 132)
        painter.setBrush(color)
        painter.drawRoundedRect(QRectF(0.0, 0.0, width, float(self.height())), radius, radius)

class sweep_progress_bar(QWidget):
    # 跟内核加载窗一模一样的跑马灯：正常跑两趟，停一秒，再继续
    move_duration = 1200
    pause_duration = 1000
    stages = (('move', move_duration), ('move', move_duration), ('pause', pause_duration))
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedHeight(3)
        self.elapsed_clock = QElapsedTimer()
        self.elapsed_clock.start()
        self.elapsed_time = 0.0
        self.cycle_total = float(sum(duration for _, duration in self.stages))
        self.animation_timer = QTimer(self)
        self.animation_timer.setTimerType(Qt.TimerType.PreciseTimer)
        self.animation_timer.setInterval(0)
        self.animation_timer.timeout.connect(self.advance)
        self.animation_timer.start()
    def advance(self):
        self.elapsed_time = self.elapsed_clock.elapsed() % self.cycle_total
        self.update()
    def current_state(self):
        remaining_time = self.elapsed_time
        for stage_kind, duration in self.stages:
            if remaining_time < duration:
                if stage_kind == 'pause':
                    return 0.0, False
                return remaining_time / duration, True
            remaining_time -= duration
        return 0.0, False
    def paintEvent(self, event):
        position, visible = self.current_state()
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        radius = self.height() / 2.0
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(90, 120, 170, 55))
        painter.drawRoundedRect(QRectF(self.rect()), radius, radius)
        if visible:
            block_length = self.width() * 0.30
            travel_span = self.width() + block_length
            block_left = -block_length + travel_span * position
            painter.setBrush(QColor(120, 190, 255))
            painter.drawRoundedRect(QRectF(block_left, 0.0, block_length, float(self.height())), radius, radius)

# ========== 可拖动的小块 : 数字 / 运算符 / 括号 ==========
tile_registry = {}

class drag_tile(QWidget):
    # 能被拖到算式框里的小块：数字拖上去就被“用掉”，运算符和括号可以一直用
    def __init__(self, kind, text, parent=None, pixel_size=20):
        super().__init__(parent)
        self.kind = kind
        self.text = text
        self.used = False
        self.drag_start_position = None
        self.drag_in_progress = False
        self.active_drag = None
        self.active_drag_pixmap = None
        self.hover_progress = 0.0
        self.drop_handler = None
        self.setCursor(Qt.CursorShape.OpenHandCursor)
        self.setFont(make_font(pixel_size, True))
        self.setToolTip('按住拖到上面的算式框里')
        if self.kind == 'number':
            tile_key = id(self)
            tile_registry[tile_key] = self
            # 控件被销毁（关窗 / 换界面）就把登记表里的这条清掉，别留着指向已删控件的死引用
            self.destroyed.connect(lambda *_: tile_registry.pop(tile_key, None))
        self.hover_animation = QVariantAnimation(self)
        self.hover_animation.setDuration(160)
        self.hover_animation.valueChanged.connect(self.update_hover_progress)

    def update_hover_progress(self, value):
        self.hover_progress = float(value)
        self.update()

    def enterEvent(self, event):
        if not self.used:
            self.hover_animation.stop()
            self.hover_animation.setStartValue(self.hover_progress)
            self.hover_animation.setEndValue(1.0)
            self.hover_animation.start()
        super().enterEvent(event)

    def leaveEvent(self, event):
        self.hover_animation.stop()
        self.hover_animation.setStartValue(self.hover_progress)
        self.hover_animation.setEndValue(0.0)
        self.hover_animation.start()
        super().leaveEvent(event)

    def set_used(self, used):
        self.used = used
        self.hover_progress = 0.0
        self.setCursor(Qt.CursorShape.ForbiddenCursor if used else Qt.CursorShape.OpenHandCursor)
        self.update()

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and not self.used:
            self.drag_start_position = event.position().toPoint()
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self.drag_in_progress:
            # 拖动已经在跑了，这时再起一个拖拽就是嵌套，会直接把程序带崩
            return
        if self.used or self.drag_start_position is None:
            super().mouseMoveEvent(event)
            return
        moved_distance = (event.position().toPoint() - self.drag_start_position).manhattanLength()
        if moved_distance < 8:
            return
        self.start_drag()
        self.drag_start_position = None
        super().mouseMoveEvent(event)

    def grab_transparent_pixmap(self):
        # 拖动时跟着鼠标的那张小图：底子必须是透明的，不然会带一块黑底 / 白底
        # 这里是照着 paintEvent 自己画一遍，不走 self.render()：带透明效果层的控件再被 render 容易出事
        device_ratio = self.devicePixelRatioF()
        pixmap = QPixmap(int(self.width() * device_ratio), int(self.height() * device_ratio))
        pixmap.setDevicePixelRatio(device_ratio)
        pixmap.fill(Qt.GlobalColor.transparent)
        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        face_rect = QRectF(QRectF(self.rect()).adjusted(1.0, 1.0, -1.0, -1.0))
        paint_glass_face(painter, face_rect, 0.0, max(0.55, self.hover_progress), chip_radius)
        painter.setFont(self.font())
        painter.setPen(text_dark)
        painter.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, self.text)
        painter.end()
        return pixmap

    def start_drag(self):
        if self.drag_in_progress:
            return
        self.drag_in_progress = True
        drag = None
        try:
            drag = QDrag(self)
            payload = json.dumps({
                'kind': self.kind,
                'text': self.text,
                'tile': id(self) if self.kind == 'number' else 0,
            })
            mime_data = QMimeData()
            mime_data.setData(token_mime_type, payload.encode('utf-8'))
            drag.setMimeData(mime_data)
            dragged_pixmap = self.grab_transparent_pixmap()
            drag.setPixmap(dragged_pixmap)
            drag.setHotSpot(self.rect().center())
            # 拖拽对象和光标图在 exec 期间必须有人拿着，否则可能被回收掉
            self.active_drag = drag
            self.active_drag_pixmap = dragged_pixmap
            allowed_action = Qt.DropAction.MoveAction if self.kind == 'number' else Qt.DropAction.CopyAction
            result_action = drag.exec(allowed_action)
        except Exception:
            write_glass_debug('[拖拽/ERR] ' + traceback.format_exc())
            result_action = Qt.DropAction.IgnoreAction
        finally:
            self.drag_in_progress = False
            self.active_drag = None
            self.active_drag_pixmap = None
        if self.kind == 'number' and result_action == Qt.DropAction.MoveAction:
            try:
                if self.drop_handler is not None:
                    self.drop_handler(self)
                else:
                    self.set_used(True)
            except Exception:
                write_glass_debug('[拖拽消费/ERR] ' + traceback.format_exc())

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        if self.used:
            painter.setOpacity(0.35)
        face_rect = QRectF(self.rect().adjusted(1, 1, -1, -1))
        paint_glass_face(painter, face_rect, 0.0, self.hover_progress, chip_radius)
        painter.setFont(self.font())
        painter.setPen(text_dark)
        painter.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, self.text)

class expression_box(QWidget):
    # 算式框 : 把数字 / 运算符 / 括号拖进来，按顺序排成一条算式；点一下块就把它拿掉
    def __init__(self, parent=None):
        super().__init__(parent)
        self.tokens = []
        self.drop_active = False
        self.token_released_callback = None
        self.setAcceptDrops(True)
        self.setFont(make_font(24, True))
        self.token_height = 54
        self.token_gap = 8
        self.padding = 14

    def set_font_size(self, pixel_size):
        self.setFont(make_font(pixel_size, True))
        self.update()

    def clear_tokens(self, notify=True):
        for token in self.tokens:
            self.release_token(token, notify)
        self.tokens = []
        self.update()

    def release_token(self, token, notify=True):
        # 数字块被拿掉了要交给关卡界面，让它退回格子里
        if not token['tile']:
            return
        tile = tile_registry.get(token['tile'])
        if tile is None:
            return
        try:
            if notify and self.token_released_callback is not None:
                self.token_released_callback(tile)
            else:
                tile.set_used(False)
        except RuntimeError:
            # 控件已经被销毁（换题 / 关窗之后残留的引用），把登记表里的死引用清掉就行
            tile_registry.pop(token['tile'], None)

    def insert_position(self):
        # 落点：括号对中间那个空槽，新块插在槽前面，所以“数可以拖到中间”
        for index in range(len(self.tokens) - 1, -1, -1):
            if self.tokens[index]['kind'] == 'slot':
                return index
        return len(self.tokens)

    def append_token(self, kind, text, tile_id):
        insert_at = self.insert_position()
        if kind == 'bracket':
            # 一个“（）”拖上来就得到一整对括号，中间留个空槽等数字 / 运算符
            pair_tokens = [
                {'kind': 'operator', 'text': '(', 'tile': 0},
                {'kind': 'slot', 'text': '', 'tile': 0},
                {'kind': 'operator', 'text': ')', 'tile': 0},
            ]
            self.tokens[insert_at:insert_at] = pair_tokens
        else:
            self.tokens.insert(insert_at, {'kind': kind, 'text': text, 'tile': tile_id})
        self.update()

    def remove_token_at(self, index):
        if 0 <= index < len(self.tokens):
            self.release_token(self.tokens[index])
            self.tokens.pop(index)
            self.update()

    def expression_text(self):
        return ''.join(token['text'] for token in self.tokens if token['kind'] != 'slot')

    def number_count_used(self):
        return sum(1 for token in self.tokens if token['kind'] == 'number')

    def token_layout(self):
        # 一行一行排，排不下就换行；空槽不占块，只留一小段空隙给括号撑开
        metrics = QFontMetrics(self.font())
        layout = []
        current_x = float(self.padding)
        current_y = float(self.padding)
        for index, token in enumerate(self.tokens):
            if token['kind'] == 'slot':
                current_x += 22.0
                continue
            token_width = max(46.0, float(metrics.horizontalAdvance(token['text'])) + 26.0)
            if current_x + token_width > self.width() - self.padding and current_x > self.padding:
                current_x = float(self.padding)
                current_y += self.token_height + self.token_gap
            layout.append((index, QRectF(current_x, current_y, token_width, float(self.token_height))))
            current_x += token_width + self.token_gap
        return layout

    def dragEnterEvent(self, event):
        if event.mimeData().hasFormat(token_mime_type):
            self.drop_active = True
            self.update()
            event.acceptProposedAction()
            return
        event.ignore()

    def dragMoveEvent(self, event):
        if event.mimeData().hasFormat(token_mime_type):
            event.acceptProposedAction()

    def dragLeaveEvent(self, event):
        self.drop_active = False
        self.update()

    def dropEvent(self, event):
        self.drop_active = False
        payload_text = bytes(event.mimeData().data(token_mime_type)).decode('utf-8')
        payload = json.loads(payload_text)
        self.append_token(payload['kind'], payload['text'], payload.get('tile', 0))
        if payload['kind'] == 'number':
            event.setDropAction(Qt.DropAction.MoveAction)
        else:
            event.setDropAction(Qt.DropAction.CopyAction)
        event.accept()

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            press_position = event.position()
            for index, token_rect in self.token_layout():
                if token_rect.contains(press_position):
                    self.remove_token_at(index)
                    return
        super().mousePressEvent(event)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        panel_rect = QRectF(self.rect().adjusted(1, 1, -1, -1))
        path = QPainterPath()
        path.addRoundedRect(panel_rect, 18.0, 18.0)
        gradient = QLinearGradient(0.0, panel_rect.top(), 0.0, panel_rect.bottom())
        gradient.setColorAt(0.0, QColor(255, 255, 255, 120))
        gradient.setColorAt(1.0, QColor(255, 255, 255, 70))
        painter.fillPath(path, gradient)
        border_color = QColor(74, 140, 255, 230) if self.drop_active else QColor(255, 255, 255, 190)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(border_color, 2.2 if self.drop_active else 1.3, Qt.PenStyle.SolidLine if self.drop_active else Qt.PenStyle.SolidLine))
        painter.drawPath(path)

        if not self.tokens:
            painter.setFont(make_font(18, False))
            painter.setPen(QColor(90, 108, 136, 175))
            painter.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, '把下面的数字和运算符拖到这里')
            return

        metrics = QFontMetrics(self.font())
        for token_index, token_rect in self.token_layout():
            token = self.tokens[token_index]
            token_path = QPainterPath()
            token_path.addRoundedRect(token_rect, 12.0, 12.0)
            if token['kind'] == 'number':
                token_gradient = QLinearGradient(0.0, token_rect.top(), 0.0, token_rect.bottom())
                token_gradient.setColorAt(0.0, QColor(108, 164, 255, 235))
                token_gradient.setColorAt(1.0, QColor(52, 110, 226, 235))
                painter.fillPath(token_path, token_gradient)
                painter.setPen(QColor(255, 255, 255))
            else:
                painter.fillPath(token_path, QColor(255, 255, 255, 210))
                painter.setPen(text_dark)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(QColor(255, 255, 255, 220), 1.2))
            painter.drawPath(token_path)
            if token['kind'] == 'number':
                painter.setPen(QColor(255, 255, 255))
            else:
                painter.setPen(text_dark)
            painter.setFont(self.font())
            painter.drawText(token_rect, Qt.AlignmentFlag.AlignCenter, token['text'])

# ========== 选择窗 ==========
class mode_select_window(glass_window_base):
    # 液态玻璃模式选择窗 : 整体淡入 → 选项从左往右滑入 → 选了就滑出、压暗、扩窗 → 生成页
    def __init__(self, finished_callback):
        super().__init__('24 点 - 选择模式', QPixmap(icon_paths['title']))
        self.finished_callback = finished_callback
        self.transition_running = False
        self.selected_difficulty = default_difficulty_name
        self.selected_operation = default_operation_name
        self.generated_questions = []
        self.generated_count = 0
        self.animated_items = []

        self.setWindowOpacity(0.0)
        self.resize(select_window_width, select_window_height)
        self.build_select_page()
        self.build_generating_page()
        self.place_window()
        self.capture_background()

        self.level_timer = QTimer(self)
        self.level_timer.setInterval(state_poll_interval_ms)
        self.level_timer.timeout.connect(self.poll_generation_state)

    def showEvent(self, event):
        super().showEvent(event)
        self.window_fade_animation = QPropertyAnimation(self, b'windowOpacity', self)
        self.window_fade_animation.setDuration(320)
        self.window_fade_animation.setStartValue(0.0)
        self.window_fade_animation.setEndValue(1.0)
        self.window_fade_animation.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.window_fade_animation.start()
        QTimer.singleShot(140, self.play_appear_animation)

    def add_animated_item(self, widget, final_position, duration=440):
        opacity_effect = QGraphicsOpacityEffect(widget)
        opacity_effect.setOpacity(0.0)
        widget.setGraphicsEffect(opacity_effect)
        self.animated_items.append({
            'widget': widget,
            'final_position': QPoint(final_position),
            'duration': duration,
            'effect': opacity_effect,
        })

    def build_select_page(self):
        panel_rect = self.panel_rect()
        page_width = panel_rect.width()
        page_height = panel_rect.height()

        self.select_page = QWidget(self)
        self.select_page.setGeometry(panel_rect)
        page = self.select_page

        title = glass_title_label('请选择模式', page, 26)
        title.setGeometry(0, 24, page_width, 46)
        self.add_animated_item(title, QPoint(0, 24))

        close_chip = glass_chip('×', page, 18, False)
        close_chip.setGeometry(page_width - 46, 14, 34, 34)
        close_chip.set_click_callback(lambda _text: self.fade_out_and_close())

        difficulty_caption = caption_label('选择难度', page)
        difficulty_caption.setGeometry(56, 88, 200, 22)

        difficulty_names = list(difficulty_table.keys())
        difficulty_row_width = len(difficulty_names) * difficulty_chip_width + (len(difficulty_names) - 1) * 16
        difficulty_left = (page_width - difficulty_row_width) // 2
        self.difficulty_chips = []
        for index, name in enumerate(difficulty_names):
            chip = glass_chip(name, page)
            chip.setGeometry(difficulty_left + index * (difficulty_chip_width + 16), 114, difficulty_chip_width, main_chip_height)
            chip.set_click_callback(self.select_difficulty)
            chip.set_selected(name == self.selected_difficulty, animated=False)
            self.difficulty_chips.append(chip)
            self.add_animated_item(chip, chip.pos())

        operation_caption = caption_label('选择运算', page)
        operation_caption.setGeometry(56, 182, 220, 22)

        primary_names = list(primary_operation_groups)
        primary_row_width = len(primary_names) * main_chip_width + (len(primary_names) - 1) * 20
        primary_left = (page_width - primary_row_width) // 2
        self.operation_chips = []
        for index, name in enumerate(primary_names):
            chip = glass_chip(name, page)
            chip.setGeometry(primary_left + index * (main_chip_width + 20), 208, main_chip_width, main_chip_height)
            chip.set_click_callback(self.select_operation)
            chip.set_selected(name == self.selected_operation, animated=False)
            self.operation_chips.append(chip)
            self.add_animated_item(chip, chip.pos())

        detail_caption = caption_label('更多组合', page)
        detail_caption.setGeometry(56, 274, 220, 22)

        detail_names = list(detail_operation_groups)
        detail_gap = 12
        detail_per_row = 5
        detail_row_width = detail_per_row * detail_chip_width + (detail_per_row - 1) * detail_gap
        detail_left = (page_width - detail_row_width) // 2
        self.detail_chips = []
        for index, name in enumerate(detail_names):
            row_index = index // detail_per_row
            column_index = index % detail_per_row
            chip = glass_chip(name, page, 14, True)
            chip.setGeometry(
                detail_left + column_index * (detail_chip_width + detail_gap),
                300 + row_index * (detail_chip_height + 14),
                detail_chip_width, detail_chip_height,
            )
            chip.set_click_callback(self.select_operation)
            chip.set_selected(name == self.selected_operation, animated=False)
            self.detail_chips.append(chip)
            self.add_animated_item(chip, chip.pos())

        self.start_chip = glass_chip('开始生成', page, 18, True)
        self.start_chip.setGeometry((page_width - 240) // 2, page_height - 92, 240, 56)
        self.start_chip.set_click_callback(lambda _text: self.start_exit_transition())
        self.start_chip.set_selected(True, animated=False)
        self.add_animated_item(self.start_chip, self.start_chip.pos())

    def play_appear_animation(self):
        for index, item in enumerate(self.animated_items):
            widget = item['widget']
            final_position = item['final_position']
            widget.move(final_position + QPoint(-90, 0))
            item['effect'].setOpacity(0.0)
            appear_group = QParallelAnimationGroup(self)
            move_animation = QPropertyAnimation(widget, b'pos', self)
            move_animation.setDuration(item['duration'])
            move_animation.setStartValue(final_position + QPoint(-90, 0))
            move_animation.setEndValue(final_position)
            move_animation.setEasingCurve(QEasingCurve.Type.OutCubic)
            fade_animation = QPropertyAnimation(item['effect'], b'opacity', self)
            fade_animation.setDuration(item['duration'])
            fade_animation.setStartValue(0.0)
            fade_animation.setEndValue(1.0)
            appear_group.addAnimation(move_animation)
            appear_group.addAnimation(fade_animation)
            QTimer.singleShot(index * 55, appear_group.start)

    def select_difficulty(self, name):
        if self.transition_running:
            return
        self.selected_difficulty = name
        for chip in self.difficulty_chips:
            chip.set_selected(chip.text == name)

    def select_operation(self, name):
        if self.transition_running:
            return
        self.selected_operation = name
        for chip in self.operation_chips + self.detail_chips:
            chip.set_selected(chip.text == name)

    def build_generating_page(self):
        self.generating_page = QWidget(self)
        self.generating_page.setGeometry(self.panel_rect())
        self.generating_page.hide()

        self.generating_icon = QLabel(self.generating_page)
        icon_pixmap = QPixmap(icon_paths['info'])
        self.generating_icon.setPixmap(icon_pixmap.scaled(
            generating_icon_size, generating_icon_size,
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        ))
        self.generating_icon.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.generating_text = QLabel('正在生成关卡', self.generating_page)
        self.generating_text.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.generating_text.setFont(make_font(22, True))
        self.generating_text.setStyleSheet('color: rgba(26, 42, 74, 235); background: transparent;')

        self.generating_counter = QLabel('0 / ' + str(question_count), self.generating_page)
        self.generating_counter.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.generating_counter.setFont(make_font(14, False))
        self.generating_counter.setStyleSheet('color: rgba(46, 62, 88, 170); background: transparent;')

        self.generating_bar = sweep_progress_bar(self.generating_page)
        self.generating_opacity_effect = QGraphicsOpacityEffect(self.generating_page)
        self.generating_opacity_effect.setOpacity(0.0)
        self.generating_page.setGraphicsEffect(self.generating_opacity_effect)

    def layout_generating_page(self):
        if not hasattr(self, 'generating_page'):
            return
        panel_rect = self.panel_rect()
        page_width = panel_rect.width()
        page_height = panel_rect.height()
        self.generating_icon.setGeometry((page_width - generating_icon_size) // 2,
                                         int(page_height * 0.16), generating_icon_size, generating_icon_size)
        self.generating_text.setGeometry(0, int(page_height * 0.44), page_width, 40)
        self.generating_counter.setGeometry(0, int(page_height * 0.44) + 42, page_width, 26)
        self.generating_bar.setGeometry(60, page_height - 74, page_width - 120, 3)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if not hasattr(self, 'select_page'):
            return
        panel_rect = self.panel_rect()
        self.select_page.setGeometry(panel_rect)
        self.generating_page.setGeometry(panel_rect)
        self.layout_generating_page()

    def start_exit_transition(self):
        if self.transition_running:
            return
        self.transition_running = True
        exit_group = QParallelAnimationGroup(self)
        for item in self.animated_items:
            widget = item['widget']
            slide_animation = QPropertyAnimation(widget, b'pos', self)
            slide_animation.setDuration(380)
            slide_animation.setStartValue(widget.pos())
            slide_animation.setEndValue(widget.pos() + QPoint(240, 0))
            slide_animation.setEasingCurve(QEasingCurve.Type.InCubic)
            fade_animation = QPropertyAnimation(item['effect'], b'opacity', self)
            fade_animation.setDuration(380)
            fade_animation.setStartValue(item['effect'].opacity())
            fade_animation.setEndValue(0.0)
            exit_group.addAnimation(slide_animation)
            exit_group.addAnimation(fade_animation)
        exit_group.finished.connect(self.clear_select_page)
        self.exit_group = exit_group
        exit_group.start()

    def clear_select_page(self):
        # 先把旧画面整块收掉，别让它跟着窗口一起变大留下残影
        self.select_page.hide()
        opacity_animation = QPropertyAnimation(self, b'windowOpacity', self)
        opacity_animation.setDuration(200)
        opacity_animation.setStartValue(self.windowOpacity())
        opacity_animation.setEndValue(0.5)
        opacity_animation.setEasingCurve(QEasingCurve.Type.OutCubic)
        opacity_animation.finished.connect(self.expand_window)
        self.opacity_animation = opacity_animation
        opacity_animation.start()

    def expand_window(self):
        frame_center = self.frameGeometry().center()
        expanded_rect = QRect(
            frame_center.x() - expanded_window_width // 2,
            frame_center.y() - expanded_window_height // 2,
            expanded_window_width, expanded_window_height,
        )
        expand_animation = QPropertyAnimation(self, b'geometry', self)
        expand_animation.setDuration(440)
        expand_animation.setStartValue(self.geometry())
        expand_animation.setEndValue(expanded_rect)
        expand_animation.setEasingCurve(QEasingCurve.Type.OutCubic)
        expand_animation.finished.connect(self.show_generating_page)
        self.expand_animation = expand_animation
        expand_animation.start()

    def show_generating_page(self):
        # 窗口到位之后新画面才出来，旧图早收掉了，不会牵着
        self.layout_generating_page()
        self.generating_page.show()
        self.generating_opacity_effect.setOpacity(0.0)
        page_fade_group = QParallelAnimationGroup(self)
        content_fade = QPropertyAnimation(self.generating_opacity_effect, b'opacity', self)
        content_fade.setDuration(240)
        content_fade.setStartValue(0.0)
        content_fade.setEndValue(1.0)
        window_fade = QPropertyAnimation(self, b'windowOpacity', self)
        window_fade.setDuration(240)
        window_fade.setStartValue(0.5)
        window_fade.setEndValue(1.0)
        window_fade.setEasingCurve(QEasingCurve.Type.OutCubic)
        page_fade_group.addAnimation(content_fade)
        page_fade_group.addAnimation(window_fade)
        page_fade_group.finished.connect(self.start_generation)
        self.page_fade_group = page_fade_group
        page_fade_group.start()

    def start_generation(self):
        # 出题丢给后台线程，界面只盯 state 文件，进度条照跑不误
        self.generated_questions = []
        self.generated_count = 0
        self.generation_clock = QElapsedTimer()
        self.generation_clock.start()
        self.generating_text.setText('正在生成关卡')
        self.generating_counter.setText('0 / ' + str(question_count))
        clear_level_transfer_files()
        self.generation_thread = question_generation_thread(
            self.selected_difficulty, self.selected_operation, question_count, question_generate_total_limit_ms,
        )
        self.generation_thread.start()
        self.level_timer.start()

    def poll_generation_state(self):
        # 只读中转文件：running 就刷数字，done 就把 topic 里的题目取回来，failed 就提示换组合
        state = read_json_file(level_state_path)
        if state is None:
            return
        done_count = state.get('done', 0)
        total_count = state.get('total', question_count)
        self.generating_counter.setText(str(done_count) + ' / ' + str(total_count))
        status = state.get('status', '')
        if status == 'done':
            self.level_timer.stop()
            topic = read_json_file(level_topic_path)
            questions = topic.get('questions', []) if topic else []
            if len(questions) < total_count:
                self.generating_text.setText('读题目文件失败，请重试')
                print('[Select/LEVEL|ED] topic 文件题目不够:', len(questions))
                return
            self.generated_questions = questions
            self.generated_count = total_count
            self.generating_text.setText('关卡已生成')
            QTimer.singleShot(360, self.finish_generation)
            return
        if status in ('failed', 'stopped'):
            self.level_timer.stop()
            message = state.get('message') or '这组配置太难随机，换个运算组合试试'
            self.generating_text.setText(message)
            print('[Select/LEVEL|ED] 生成结束:', status, message)

    def stop_generation_thread(self):
        thread = getattr(self, 'generation_thread', None)
        if thread is not None and thread.is_alive():
            thread.stop_requested = True

    def closeEvent(self, event):
        self.stop_generation_thread()
        super().closeEvent(event)

    def finish_generation(self):
        self.level_payload = {
            'difficulty': self.selected_difficulty,
            'operations': self.selected_operation,
            'questions': self.generated_questions,
        }
        # 先把自己藏起来（藏起来不算关闭，程序不会跟着退出），
        # 再叫下一扇窗起来，这样它抓背景抓不到我，也不会留残影
        self.hide()
        if self.finished_callback is not None:
            QTimer.singleShot(90, self.deliver_level)
        else:
            self.close()

    def deliver_level(self):
        self.finished_callback(self.level_payload)
        self.close()

# ========== 关卡界面 ==========
class game_window(glass_window_base):
    # 一题一屏 : 九个随机数字 + 运算符 / 括号，全部靠拖动摆进算式框
    def __init__(self, level, finished_callback=None):
        super().__init__('24 点 - GW', QPixmap(icon_paths['title']))
        self.finished_callback = finished_callback
        self.questions = level['questions']
        self.difficulty_name = level['difficulty']
        self.operation_group_name = level['operations']
        self.operation_symbol_list = [operation_symbols[name] for name in operation_groups[self.operation_group_name]]
        self.required_minimum_numbers = difficulty_table[self.difficulty_name]['numbers_used_min']
        self.current_index = 0
        self.results = []
        self.animated_items = []
        self.total_clock = QElapsedTimer()
        self.question_clock = QElapsedTimer()

        self.setWindowOpacity(0.0)
        self.resize(game_window_width, game_window_height)
        self.build_question_page()
        self.build_score_page()
        self.place_window()
        self.capture_background()

        self.tick_timer = QTimer(self)
        self.tick_timer.setInterval(100)
        self.tick_timer.timeout.connect(self.update_time_display)

    def add_animated_item(self, widget):
        opacity_effect = QGraphicsOpacityEffect(widget)
        opacity_effect.setOpacity(0.0)
        widget.setGraphicsEffect(opacity_effect)
        self.animated_items.append({
            'widget': widget,
            'final_position': QPoint(widget.pos()),
            'effect': opacity_effect,
        })

    def build_question_page(self):
        panel_rect = self.panel_rect()
        page_width = panel_rect.width()
        page_height = panel_rect.height()

        self.question_page = QWidget(self)
        self.question_page.setGeometry(panel_rect)
        page = self.question_page

        self.index_label = QLabel('第 1 / 10 题', page)
        self.index_label.setFont(make_font(17, True))
        self.index_label.setStyleSheet('color: rgba(26, 42, 74, 240); background: transparent;')
        self.index_label.setGeometry(48, 20, 320, 30)

        self.target_label = QLabel('目标 ' + str(target_value), page)
        self.target_label.setFont(make_font(15, False))
        self.target_label.setStyleSheet('color: rgba(46, 62, 88, 190); background: transparent;')
        self.target_label.setGeometry(page_width - 400, 22, 320, 26)
        self.target_label.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)

        self.time_label = QLabel('剩余 ' + ('%.1f' % question_time_limit) + ' 秒', page)
        self.time_label.setFont(make_font(15, True))
        self.time_label.setStyleSheet('color: rgba(52, 110, 226, 230); background: transparent;')
        self.time_label.setGeometry(page_width - 400, 50, 320, 24)
        self.time_label.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)

        # 右上角关闭键：跟选择窗同款小圆片，点了先淡出再关
        self.question_close_chip = glass_chip('×', page, 18, False)
        self.question_close_chip.setGeometry(page_width - 46, 14, 34, 34)
        self.question_close_chip.set_click_callback(lambda _text: self.fade_out_and_close())

        self.time_bar = thin_time_bar(page)
        self.time_bar.setGeometry(48, 82, page_width - 96, 4)

        self.expression_panel = expression_box(page)
        self.expression_panel.setGeometry(48, 100, page_width - 96, 110)
        self.add_animated_item(self.expression_panel)

        self.number_tiles = []
        self.number_order = []
        self.number_tile_effects = {}
        # 一关里数字最多的那题决定要建几个格子（简单 4 个 → 超难 12 个），
        # 列数跟着数字个数走，超过 9 个就变成更宽的矩阵
        self.maximum_number_count = max(len(question['numbers']) for question in self.questions)
        self.number_columns = number_grid_column_count(self.maximum_number_count)
        grid_width = self.number_columns * number_tile_width + (self.number_columns - 1) * number_tile_gap
        self.number_grid_left = (page_width - grid_width) // 2
        self.number_grid_top = 222
        for slot_index in range(self.maximum_number_count):
            tile = drag_tile('number', '0', page, 22)
            tile.setGeometry(0, 0, number_tile_width, number_tile_height)
            tile.drop_handler = self.consume_number_tile
            tile_effect = QGraphicsOpacityEffect(tile)
            tile_effect.setOpacity(0.0)
            tile.setGraphicsEffect(tile_effect)
            self.number_tiles.append(tile)
            self.number_order.append(tile)
            self.number_tile_effects[id(tile)] = tile_effect
        self.expression_panel.token_released_callback = self.return_number_tile
        self.place_number_tiles_instantly()

        # 括号只出一个按钮：拖上去就是完整一对（），中间留空槽，数字可以直接拖进括号里
        operation_names = list(self.operation_symbol_list) + ['（ ）']
        self.operator_tiles = []
        # 数字排几行就往下让几行，别跟矩阵压在一起
        number_row_count = (self.maximum_number_count + self.number_columns - 1) // self.number_columns
        operator_row_top = max(
            452,
            self.number_grid_top + number_row_count * (number_tile_height + number_tile_gap) + 8,
        )
        row_count = len(operation_names)
        row_width = row_count * operator_tile_width + (row_count - 1) * operator_tile_gap
        row_left = (page_width - row_width) // 2
        for column_index, name in enumerate(operation_names):
            tile_kind = 'bracket' if name.startswith('（') else 'operator'
            tile = drag_tile(tile_kind, name, page, 18)
            tile.setGeometry(
                row_left + column_index * (operator_tile_width + operator_tile_gap),
                operator_row_top, operator_tile_width, operator_tile_height,
            )
            self.operator_tiles.append(tile)
            self.add_animated_item(tile)

        self.submit_chip = glass_chip('提交', page, 18, True)
        self.submit_chip.setGeometry((page_width - 240) // 2, 512, 240, 58)
        self.submit_chip.set_selected(True, animated=False)
        self.submit_chip.set_click_callback(lambda _text: self.submit_answer())
        self.add_animated_item(self.submit_chip)

        self.hint_label = QLabel('把数字和运算符拖到上面的算式框里，点算式里的块可以拿掉', page)
        self.hint_label.setFont(make_font(13, False))
        self.hint_label.setStyleSheet('color: rgba(70, 88, 116, 180); background: transparent;')
        self.hint_label.setGeometry(0, 584, page_width, 26)
        self.hint_label.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.build_feedback_page(page)

    # ---------- 判题结果层 ----------
    def build_feedback_page(self, parent_page):
        # 判定之后盖在题目页上面的一层：中间一个大勾 / 大叉，下面一句结论
        page_width = parent_page.width()
        page_height = parent_page.height()
        self.feedback_page = QWidget(parent_page)
        self.feedback_page.setGeometry(0, 0, page_width, page_height)
        self.feedback_page.hide()

        icon_top = int(page_height * 0.22)
        # 记住居中位置：滑出去的动画不再改动它，下一次仍从这个点滑回来，不会一次比一次往左歪
        self.feedback_icon_home = QPoint((page_width - feedback_icon_size) // 2, icon_top)
        self.feedback_label_home = QPoint(0, icon_top + feedback_icon_size + 20)

        self.feedback_icon = QLabel(self.feedback_page)
        self.feedback_icon.setGeometry(
            self.feedback_icon_home.x(), self.feedback_icon_home.y(), feedback_icon_size, feedback_icon_size,
        )
        self.feedback_icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.feedback_icon_effect = QGraphicsOpacityEffect(self.feedback_icon)
        self.feedback_icon_effect.setOpacity(0.0)
        self.feedback_icon.setGraphicsEffect(self.feedback_icon_effect)

        self.feedback_label = QLabel('恭喜你答对了', self.feedback_page)
        self.feedback_label.setGeometry(self.feedback_label_home.x(), self.feedback_label_home.y(), page_width, 56)
        self.feedback_label.setFont(make_font(31, True))
        self.feedback_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.feedback_label.setStyleSheet('color: rgba(38, 150, 100, 245); background: transparent;')
        self.feedback_label_effect = QGraphicsOpacityEffect(self.feedback_label)
        self.feedback_label_effect.setOpacity(0.0)
        self.feedback_label.setGraphicsEffect(self.feedback_label_effect)

        # 勾和叉先画好缓存着，判定的时候直接换图，不要再临时画
        self.check_pixmap = self.make_feedback_pixmap('check')
        self.cross_pixmap = self.make_feedback_pixmap('cross')

    def make_feedback_pixmap(self, kind):
        # 自己把勾 / 叉画成一张透明底图片：绿色勾、红色叉，不带外面一圈底色
        pixmap = QPixmap(feedback_icon_size, feedback_icon_size)
        pixmap.fill(Qt.GlobalColor.transparent)
        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        icon_path = QPainterPath()
        size = float(feedback_icon_size)
        if kind == 'check':
            pen_color = QColor(38, 168, 104, 245)
            icon_path.moveTo(size * 0.18, size * 0.54)
            icon_path.lineTo(size * 0.41, size * 0.77)
            icon_path.lineTo(size * 0.82, size * 0.26)
            pen_width = size * 0.12
        else:
            pen_color = QColor(216, 74, 74, 245)
            icon_path.moveTo(size * 0.24, size * 0.24)
            icon_path.lineTo(size * 0.76, size * 0.76)
            icon_path.moveTo(size * 0.76, size * 0.24)
            icon_path.lineTo(size * 0.24, size * 0.76)
            pen_width = size * 0.11
        icon_pen = QPen(pen_color, pen_width)
        icon_pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        icon_pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        painter.setPen(icon_pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawPath(icon_path)
        painter.end()
        return pixmap

    def play_answer_exit(self, next_step):
        # 判定之后先把现有内容整排向右弹走（连同透明度降到 0），旧画面不会牵在那儿
        exit_group = QParallelAnimationGroup(self)
        exit_duration = 240
        targets = []
        for item in self.animated_items:
            targets.append((item['widget'], item['effect'], 1.0))
        for tile in self.number_tiles:
            tile_effect = self.number_tile_effects.get(id(tile))
            if tile_effect is not None:
                targets.append((tile, tile_effect, tile_effect.opacity()))
        for widget, effect, start_opacity in targets:
            current_position = widget.pos()
            move_animation = QPropertyAnimation(widget, b'pos', self)
            move_animation.setDuration(exit_duration)
            move_animation.setStartValue(current_position)
            move_animation.setEndValue(current_position + QPoint(feedback_slide_offset, 0))
            move_animation.setEasingCurve(QEasingCurve.Type.InCubic)
            fade_animation = QPropertyAnimation(effect, b'opacity', self)
            fade_animation.setDuration(exit_duration)
            fade_animation.setStartValue(start_opacity)
            fade_animation.setEndValue(0.0)
            exit_group.addAnimation(move_animation)
            exit_group.addAnimation(fade_animation)
        self.hint_label.hide()
        exit_group.finished.connect(next_step)
        self.answer_exit_group = exit_group
        exit_group.start()

    def show_answer_feedback(self, status):
        # 答对给绿勾 + 恭喜你答对了；答错 / 超时给红叉 + 不好意思你答错了
        is_right = (status == 'right')
        self.feedback_icon.setPixmap(self.check_pixmap if is_right else self.cross_pixmap)
        if is_right:
            self.feedback_label.setText('恭喜你答对了')
            self.feedback_label.setStyleSheet('color: rgba(38, 150, 100, 245); background: transparent;')
        elif status == 'timeout':
            self.feedback_label.setText('时间到了，这题算错')
            self.feedback_label.setStyleSheet('color: rgba(216, 74, 74, 245); background: transparent;')
        else:
            self.feedback_label.setText('不好意思你答错了')
            self.feedback_label.setStyleSheet('color: rgba(216, 74, 74, 245); background: transparent;')

        self.feedback_page.show()
        self.feedback_page.raise_()
        # 终点固定用记录下来居中位置，绝不用“当前位置”，否则每答一题就往左挪一次
        start_offset = QPoint(-90, 0)
        enter_group = QParallelAnimationGroup(self)
        for widget, effect, final_position in (
            (self.feedback_icon, self.feedback_icon_effect, self.feedback_icon_home),
            (self.feedback_label, self.feedback_label_effect, self.feedback_label_home),
        ):
            widget.move(final_position + start_offset)
            effect.setOpacity(0.0)
            move_animation = QPropertyAnimation(widget, b'pos', self)
            move_animation.setDuration(260)
            move_animation.setStartValue(final_position + start_offset)
            move_animation.setEndValue(final_position)
            move_animation.setEasingCurve(QEasingCurve.Type.OutCubic)
            fade_animation = QPropertyAnimation(effect, b'opacity', self)
            fade_animation.setDuration(260)
            fade_animation.setStartValue(0.0)
            fade_animation.setEndValue(1.0)
            enter_group.addAnimation(move_animation)
            enter_group.addAnimation(fade_animation)
        enter_group.finished.connect(lambda: QTimer.singleShot(feedback_hold_ms, self.play_feedback_exit))
        self.feedback_enter_group = enter_group
        enter_group.start()

    def play_feedback_exit(self):
        # 结论看完再向左滑走，滑干净了才轮到下一题滑回来
        exit_group = QParallelAnimationGroup(self)
        for widget, effect in ((self.feedback_icon, self.feedback_icon_effect), (self.feedback_label, self.feedback_label_effect)):
            current_position = widget.pos()
            move_animation = QPropertyAnimation(widget, b'pos', self)
            move_animation.setDuration(220)
            move_animation.setStartValue(current_position)
            move_animation.setEndValue(current_position + QPoint(-feedback_slide_offset - 40, 0))
            move_animation.setEasingCurve(QEasingCurve.Type.InCubic)
            fade_animation = QPropertyAnimation(effect, b'opacity', self)
            fade_animation.setDuration(220)
            fade_animation.setStartValue(effect.opacity())
            fade_animation.setEndValue(0.0)
            exit_group.addAnimation(move_animation)
            exit_group.addAnimation(fade_animation)
        exit_group.finished.connect(self.finish_answer_feedback)
        self.feedback_exit_group = exit_group
        exit_group.start()

    def finish_answer_feedback(self):
        # 收掉结果层，并把勾 / 叉摆回居中位置，下一题判定时还从这里起步
        self.feedback_page.hide()
        self.feedback_icon.move(self.feedback_icon_home)
        self.feedback_label.move(self.feedback_label_home)
        self.resume_question()

    def resume_question(self):
        # 结论层收掉了：要么进成绩页，要么下一题整页从左往右滑回来
        self.hint_label.show()
        if self.current_index >= len(self.questions):
            self.show_score_page()
            return
        self.begin_question()
        self.slide_in_items(self.animated_items, 0, 280, 26)
        self.slide_in_number_tiles()

    # ---------- 数字格子的补位 ----------
    def number_slot_position(self, slot_index):
        # 数字格子的固定位置：排在前面的永远挨着，只有最后面才会空出来
        return QPoint(
            self.number_grid_left + (slot_index % self.number_columns) * (number_tile_width + number_tile_gap),
            self.number_grid_top + (slot_index // self.number_columns) * (number_tile_height + number_tile_gap),
        )

    def set_active_number_count(self, number_count):
        # 这一题只开这么多格子，多出来的（比如这关最多 12 格而这题只有 6 个数）直接藏掉
        self.number_tiles = []
        for order_index, tile in enumerate(self.number_order):
            if order_index < number_count:
                self.number_tiles.append(tile)
            else:
                tile.hide()
                tile.set_used(False)
                tile_effect = self.number_tile_effects.get(id(tile))
                if tile_effect is not None:
                    tile_effect.setOpacity(0.0)

    def place_number_tiles_instantly(self):
        # 一题刚开始：数字按顺序摆回格子里，不留空
        self.set_active_number_count(len(self.questions[0]['numbers']))
        for order_index, tile in enumerate(self.number_tiles):
            tile.move(self.number_slot_position(order_index))
            tile.set_used(False)
            tile.show()
            tile_effect = self.number_tile_effects.get(id(tile))
            if tile_effect is not None:
                tile_effect.setOpacity(1.0)

    def move_tile_with_slide(self, tile, target_position, delay=0, duration=240):
        slide_animation = QPropertyAnimation(tile, b'pos', self)
        slide_animation.setDuration(duration)
        slide_animation.setStartValue(tile.pos())
        slide_animation.setEndValue(target_position)
        slide_animation.setEasingCurve(QEasingCurve.Type.OutCubic)
        QTimer.singleShot(delay, slide_animation.start)

    def fade_tile_out(self, tile, duration=180):
        effect = self.number_tile_effects.get(id(tile))
        if effect is None:
            tile.hide()
            return
        fade_animation = QPropertyAnimation(effect, b'opacity', self)
        fade_animation.setDuration(duration)
        fade_animation.setStartValue(effect.opacity())
        fade_animation.setEndValue(0.0)
        fade_animation.setEasingCurve(QEasingCurve.Type.OutCubic)
        fade_animation.finished.connect(tile.hide)
        fade_animation.start()
        self.tile_fade_animation = fade_animation

    def fade_tile_in(self, tile, duration=200):
        effect = self.number_tile_effects.get(id(tile))
        if effect is None:
            tile.show()
            return
        fade_animation = QPropertyAnimation(effect, b'opacity', self)
        fade_animation.setDuration(duration)
        fade_animation.setStartValue(0.0)
        fade_animation.setEndValue(1.0)
        fade_animation.setEasingCurve(QEasingCurve.Type.OutCubic)
        fade_animation.start()
        self.tile_fade_in_animation = fade_animation

    def consume_number_tile(self, tile):
        # 数字被拖进算式框：它自己淡出消失，后面的数字往前补，最后面才空出来
        if tile not in self.number_tiles:
            return
        used_index = self.number_tiles.index(tile)
        self.number_tiles.pop(used_index)
        tile.set_used(True)
        self.fade_tile_out(tile)
        for offset in range(used_index, len(self.number_tiles)):
            self.move_tile_with_slide(self.number_tiles[offset], self.number_slot_position(offset), 40)

    def return_number_tile(self, tile):
        # 算式框里的块被点掉了：数字淡回来，退到队尾那个空位上
        if tile in self.number_tiles:
            return
        slot_index = len(self.number_tiles)
        self.number_tiles.append(tile)
        tile.set_used(False)
        tile.show()
        target_position = self.number_slot_position(slot_index)
        tile.move(target_position + QPoint(0, 18))
        tile_effect = self.number_tile_effects.get(id(tile))
        if tile_effect is not None:
            tile_effect.setOpacity(0.0)
        self.move_tile_with_slide(tile, target_position, 0)
        self.fade_tile_in(tile)

    def slide_in_number_tiles(self):
        for order_index, tile in enumerate(self.number_tiles):
            final_position = self.number_slot_position(order_index)
            tile.move(final_position + QPoint(-70, 0))
            tile_effect = self.number_tile_effects.get(id(tile))
            if tile_effect is None:
                continue
            tile_effect.setOpacity(0.0)
            slide_group = QParallelAnimationGroup(self)
            move_animation = QPropertyAnimation(tile, b'pos', self)
            move_animation.setDuration(300)
            move_animation.setStartValue(final_position + QPoint(-70, 0))
            move_animation.setEndValue(final_position)
            move_animation.setEasingCurve(QEasingCurve.Type.OutCubic)
            fade_animation = QPropertyAnimation(tile_effect, b'opacity', self)
            fade_animation.setDuration(300)
            fade_animation.setStartValue(0.0)
            fade_animation.setEndValue(1.0)
            slide_group.addAnimation(move_animation)
            slide_group.addAnimation(fade_animation)
            QTimer.singleShot(order_index * 26, slide_group.start)

    def build_score_page(self):
        panel_rect = self.panel_rect()
        page_width = panel_rect.width()
        page_height = panel_rect.height()

        self.score_page = QWidget(self)
        self.score_page.setGeometry(panel_rect)
        self.score_page.hide()
        page = self.score_page

        self.score_title = glass_title_label('本关成绩', page, 26)
        self.score_title.setGeometry(0, 24, page_width, 46)

        self.score_big_label = QLabel('答对 0 / 10', page)
        self.score_big_label.setFont(make_font(34, True))
        self.score_big_label.setStyleSheet('color: rgba(26, 42, 74, 245); background: transparent;')
        self.score_big_label.setGeometry(0, 92, page_width, 56)
        self.score_big_label.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.score_summary_label = QLabel('总用时 0.0 秒', page)
        self.score_summary_label.setFont(make_font(15, False))
        self.score_summary_label.setStyleSheet('color: rgba(46, 62, 88, 190); background: transparent;')
        self.score_summary_label.setGeometry(0, 150, page_width, 26)
        self.score_summary_label.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.score_rows_container = QWidget(page)
        self.score_rows_container.setGeometry(88, 186, page_width - 176, 358)
        self.score_rows_layout = QVBoxLayout(self.score_rows_container)
        self.score_rows_layout.setContentsMargins(0, 0, 0, 0)
        self.score_rows_layout.setSpacing(4)

        self.score_close_chip = glass_chip('关闭', page, 18, True)
        self.score_close_chip.setGeometry((page_width - 240) // 2, page_height - 96, 240, 56)
        self.score_close_chip.set_selected(True, animated=False)
        self.score_close_chip.set_click_callback(lambda _text: self.fade_out_and_close())

    def showEvent(self, event):
        super().showEvent(event)
        self.window_fade_animation = QPropertyAnimation(self, b'windowOpacity', self)
        self.window_fade_animation.setDuration(300)
        self.window_fade_animation.setStartValue(0.0)
        self.window_fade_animation.setEndValue(1.0)
        self.window_fade_animation.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.window_fade_animation.start()
        QTimer.singleShot(180, self.start_first_question)

    def slide_in_items(self, item_list, base_delay=0, duration=280, stagger=26):
        for index, item in enumerate(item_list):
            widget = item['widget']
            final_position = item['final_position']
            item['effect'].setOpacity(0.0)
            widget.move(final_position + QPoint(-70, 0))
            slide_group = QParallelAnimationGroup(self)
            move_animation = QPropertyAnimation(widget, b'pos', self)
            move_animation.setDuration(duration)
            move_animation.setStartValue(final_position + QPoint(-70, 0))
            move_animation.setEndValue(final_position)
            move_animation.setEasingCurve(QEasingCurve.Type.OutCubic)
            fade_animation = QPropertyAnimation(item['effect'], b'opacity', self)
            fade_animation.setDuration(duration)
            fade_animation.setStartValue(0.0)
            fade_animation.setEndValue(1.0)
            slide_group.addAnimation(move_animation)
            slide_group.addAnimation(fade_animation)
            QTimer.singleShot(base_delay + index * stagger, slide_group.start)

    def start_first_question(self):
        self.total_clock.start()
        self.slide_in_items(self.animated_items, 0, 300, 26)
        self.slide_in_number_tiles()
        QTimer.singleShot(340, self.begin_question)

    def begin_question(self):
        question = self.questions[self.current_index]
        self.expression_panel.clear_tokens(False)
        self.index_label.setText('第 ' + str(self.current_index + 1) + ' / ' + str(len(self.questions)) + ' 题')
        self.set_active_number_count(len(question['numbers']))
        for order_index, tile in enumerate(self.number_tiles):
            tile.text = str(question['numbers'][order_index])
            tile.set_used(False)
            tile.show()
            tile.move(self.number_slot_position(order_index))
            tile_effect = self.number_tile_effects.get(id(tile))
            if tile_effect is not None:
                tile_effect.setOpacity(1.0)
        self.question_clock.start()
        self.time_bar.set_remaining_ratio(1.0)
        self.time_label.setText('剩余 ' + ('%.1f' % question_time_limit) + ' 秒')
        self.time_label.setStyleSheet('color: rgba(52, 110, 226, 230); background: transparent;')
        self.show_hint('把数字和运算符拖到上面的算式框里，点算式里的块可以拿掉', False)
        self.tick_timer.start()

    def update_time_display(self):
        elapsed_time = self.question_clock.elapsed() / 1000.0
        remaining_time = question_time_limit - elapsed_time
        ratio = remaining_time / question_time_limit
        self.time_bar.set_remaining_ratio(ratio)
        self.time_label.setText('剩余 ' + ('%.1f' % max(0.0, remaining_time)) + ' 秒')
        if ratio <= 0.34:
            self.time_label.setStyleSheet('color: rgba(214, 72, 72, 240); background: transparent;')
        if remaining_time <= 0.0:
            self.finish_question('timeout', '超时了，下一题')

    def submit_answer(self):
        if not self.tick_timer.isActive():
            return
        expression_text = self.expression_panel.expression_text()
        if not expression_text:
            self.show_hint('算式框还是空的', True)
            return
        question = self.questions[self.current_index]
        remaining_numbers = list(question['numbers'])
        try:
            value, used_values = evaluate_expression(expression_text)
        except expression_error as error:
            self.show_hint(str(error), True)
            return
        if len(used_values) < self.required_minimum_numbers:
            self.show_hint('这关至少要动用 ' + str(self.required_minimum_numbers) + ' 个数', True)
            return
        for used_value in used_values:
            if used_value in remaining_numbers:
                remaining_numbers.remove(used_value)
            else:
                self.show_hint('数字得用上面给你的那些', True)
                return
        if value != Fraction(target_value):
            # 算式没问题、结果不对，这就是答错：走完整判题动画，滑回来还是这道题，重答
            self.finish_question('wrong', '不好意思你答错了')
            return
        self.finish_question('right', '恭喜你答对了')

    def show_hint(self, text, is_error):
        self.hint_label.setText(text)
        if is_error:
            self.hint_label.setStyleSheet('color: rgba(214, 72, 72, 230); background: transparent;')
        else:
            self.hint_label.setStyleSheet('color: rgba(70, 88, 116, 180); background: transparent;')

    def finish_question(self, status, note):
        self.tick_timer.stop()
        if status == 'wrong':
            # 答错不算过关：不记成绩、题号不动，过完判题动画还滑回这道题重答，计时重置回五分钟
            self.play_answer_exit(lambda: self.show_answer_feedback(status))
            return
        self.results.append({
            'index': self.current_index + 1,
            'status': status,
            'time': self.question_clock.elapsed() / 1000.0,
            'expression': self.expression_panel.expression_text(),
        })
        self.current_index += 1
        # 判定不靠一句提示语：旧内容向右弹走 → 勾 / 叉 + 结论 → 向左滑走 → 下一题从左边滑回来
        self.play_answer_exit(lambda: self.show_answer_feedback(status))

    def show_score_page(self):
        right_count = sum(1 for result in self.results if result['status'] == 'right')
        total_time = self.total_clock.elapsed() / 1000.0
        self.score_big_label.setText('答对 ' + str(right_count) + ' / ' + str(len(self.questions)))
        self.score_summary_label.setText('总用时 ' + ('%.1f' % total_time) + ' 秒')

        while self.score_rows_layout.count():
            layout_item = self.score_rows_layout.takeAt(0)
            row_widget = layout_item.widget()
            if row_widget is not None:
                row_widget.deleteLater()

        for result in self.results:
            self.score_rows_layout.addWidget(self.build_score_row(result))

        self.question_page.hide()
        self.score_page.show()
        self.slide_in_score_page()

    def build_score_row(self, result):
        row = QLabel()
        if result['status'] == 'right':
            status_text = '✔ 答对'
            color = 'rgba(47, 158, 111, 235)'
        elif result['status'] == 'timeout':
            status_text = '⏱ 超时'
            color = 'rgba(214, 140, 72, 235)'
        else:
            status_text = '✘ 答错'
            color = 'rgba(214, 72, 72, 235)'
        row.setText(
            '第 ' + str(result['index']) + ' 题　　' + status_text +
            '　　用时 ' + ('%.1f' % result['time']) + ' 秒' +
            ('　　你的算式：' + result['expression'] if result['expression'] else '')
        )
        row.setFont(make_font(14, True))
        row.setFixedHeight(30)
        row.setStyleSheet('color: ' + color + '; background: transparent;')
        return row

    def slide_in_score_page(self):
        score_items = []
        for widget in (self.score_title, self.score_big_label, self.score_summary_label, self.score_rows_container, self.score_close_chip):
            effect = QGraphicsOpacityEffect(widget)
            effect.setOpacity(0.0)
            widget.setGraphicsEffect(effect)
            score_items.append({'widget': widget, 'final_position': QPoint(widget.pos()), 'effect': effect})
        self.slide_in_items(score_items, 0, 300, 55)

    def closeEvent(self, event):
        self.tick_timer.stop()
        if self.finished_callback is not None:
            self.finished_callback(self.results)
        super().closeEvent(event)

# ========== 自检 : 传 --autotest 时不开选择窗，直接在屏幕外把关卡跑一遍 ==========
autotest_report_path = os.path.join(temp_directory, 'autotest_report.txt')

def write_autotest_report(text):
    with open(autotest_report_path, 'a', encoding='utf-8') as report_file:
        report_file.write(text + '\n')

def run_autotest():
    with open(autotest_report_path, 'w', encoding='utf-8') as report_file:
        report_file.write(
            '[自检/ING] 参数 difficulty=' + default_difficulty_name +
            ' operations=' + default_operation_name +
            ' questions=' + str(question_count) +
            ' time-limit=' + str(question_time_limit) + '\n'
        )
    level_questions = []
    for question_index in range(question_count):
        question = build_question(default_difficulty_name, default_operation_name)
        level_questions.append(question)
        write_autotest_report('[自检/ING] 第 ' + str(question_index + 1) + ' 题 ' + str(question['numbers']) + ' => ' + question['solution'])
    level = {
        'difficulty': default_difficulty_name,
        'operations': default_operation_name,
        'questions': level_questions,
    }

    window = game_window(level)
    opened_windows.append(window)
    window.show()
    timeout_test = 'autotest-timeout' in command_line_options

    def save_screenshot(file_name):
        grabbed_pixmap = window.grab()
        grabbed_pixmap.save(os.path.join(temp_directory, file_name))
        write_autotest_report('[自检/ED] 截图 ' + file_name + ' ' + str(grabbed_pixmap.width()) + ' x ' + str(grabbed_pixmap.height()))

    def step_consume():
        save_screenshot('autotest_question.png')
        write_autotest_report('[自检/ED] ' + describe_window_region(window))
        write_autotest_report('[自检/ED] 原生模糊挂上没: ' + str(window.native_blur_active) +
                              '，窗口留白: ' + str(panel_margin))
        write_autotest_report('[自检/ED] 当前第 ' + str(window.current_index + 1) + ' 题，算式框内容: "' + window.expression_panel.expression_text() + '"')
        write_autotest_report('[自检/ED] 出题后的格子顺序: ' + ','.join(tile.text for tile in window.number_tiles))
        # 拖动时光标跟着的那张小图也验一下：四角必须是全透明，拖起来才不会带一块黑底 / 白底
        drag_pixmap = window.number_tiles[0].grab_transparent_pixmap()
        drag_pixmap.save(os.path.join(temp_directory, 'autotest_dragpix.png'))
        write_autotest_report(
            '[自检/ED] 拖动光标图 ' + str(drag_pixmap.width()) + 'x' + str(drag_pixmap.height()) +
            ' 左上角 alpha=' + str(drag_pixmap.toImage().pixelColor(1, 1).alpha())
        )
        first_tile = window.number_tiles[0]
        window.expression_panel.append_token('number', first_tile.text, id(first_tile))
        window.consume_number_tile(first_tile)
        write_autotest_report('[自检/ED] 拖走第一个数字后剩下: ' + ','.join(tile.text for tile in window.number_tiles))

    def step_after_consume():
        save_screenshot('autotest_consumed.png')
        write_autotest_report('[自检/ED] 拖进去之后的算式框: "' + window.expression_panel.expression_text() + '"')
        window.expression_panel.remove_token_at(0)
        write_autotest_report('[自检/ED] 拿掉之后的算式框: "' + window.expression_panel.expression_text() + '"')
        last_tile = window.number_tiles[-1]
        expected_position = window.number_slot_position(len(window.number_tiles) - 1)
        write_autotest_report('[自检/ED] 点掉算式的块后格子: ' + ','.join(tile.text for tile in window.number_tiles))
        write_autotest_report('[自检/ED] 退回来的那块位置 ' + str(last_tile.pos()) + ' / 应该在 ' + str(expected_position))
        # 括号自检：拖一个“（）”上去 → 后面的数字 / 运算符应该落进括号中间
        expression_panel = window.expression_panel
        expression_panel.append_token('bracket', '（）', 0)
        expression_panel.append_token('number', '5', 0)
        expression_panel.append_token('operator', '+', 0)
        expression_panel.append_token('number', '6', 0)
        write_autotest_report(
            '[自检/ED] 括号实测: 依次拖入（）/5/＋/6 之后算式="' + expression_panel.expression_text() +
            '"，用到的数字个数=' + str(expression_panel.number_count_used())
        )
        while expression_panel.tokens:
            expression_panel.remove_token_at(0)

    def step_after_return():
        save_screenshot('autotest_returned.png')
        if timeout_test:
            write_autotest_report('[自检/ED] 不提交，等时间条跑完看会不会强制下一题')
            return
        write_autotest_report('[自检/ED] 结束')
        window.close()

    def step_check_score():
        save_screenshot('autotest_score.png')
        score_visible = window.score_page.isVisible()
        write_autotest_report('[自检/ED] 成绩页是否出现: ' + str(score_visible))
        write_autotest_report('[自检/ED] 每题结果: ' + str(window.results))
        if score_visible:
            window.close()

    QTimer.singleShot(1000, step_consume)
    QTimer.singleShot(1800, step_after_consume)
    QTimer.singleShot(2700, step_after_return)
    if 'autotest-close' in command_line_options:
        def step_fade_close():
            write_autotest_report('[自检/ED] 关窗前的透明度: ' + str(window.windowOpacity()))
            window.fade_out_and_close()

        def step_check_fade():
            write_autotest_report('[自检/ED] 淡出中间的透明度: ' + str(window.windowOpacity()))

        def step_check_closed():
            write_autotest_report('[自检/ED] 窗口是否已经关掉: ' + str(not window.isVisible()))

        QTimer.singleShot(1200, step_fade_close)
        QTimer.singleShot(1320, step_check_fade)
        QTimer.singleShot(1900, step_check_closed)
        QTimer.singleShot(2200, app.quit)
    elif 'autotest-score' in command_line_options:
        def step_fake_score():
            window.results = []
            for row_index in range(10):
                status = 'right' if row_index % 3 == 0 else ('timeout' if row_index % 3 == 1 else 'wrong')
                window.results.append({
                    'index': row_index + 1,
                    'status': status,
                    'time': 12.4 + row_index,
                    'expression': '(9+(9+6))' if status == 'right' else '',
                })
            window.show_score_page()

        def step_grab_fake_score():
            save_screenshot('autotest_score_full.png')

        QTimer.singleShot(1200, step_fake_score)
        QTimer.singleShot(2200, step_grab_fake_score)
        QTimer.singleShot(2800, app.quit)
    elif timeout_test:
        QTimer.singleShot(7000, step_check_score)
        QTimer.singleShot(7600, app.quit)
    else:
        QTimer.singleShot(3400, app.quit)

# ========== 主流程 : 选择窗 → 关卡界面 ==========
opened_windows = []

def show_level(level):
    level_view = game_window(level)
    opened_windows.append(level_view)
    level_view.show()

if 'autotest-select' in command_line_options:
    # 只验选择窗：构造 → 截图 → 淡出关窗，全程在屏幕外面
    select_preview = mode_select_window(show_level)
    opened_windows.append(select_preview)
    select_preview.show()

    def grab_select_preview():
        preview_pixmap = select_preview.grab()
        preview_pixmap.save(os.path.join(temp_directory, 'autotest_select.png'))
        write_autotest_report('[自检/ED] 选择窗截图 ' + str(preview_pixmap.width()) + ' x ' + str(preview_pixmap.height()) +
                              ' 当前难度 ' + select_preview.selected_difficulty + ' 当前运算 ' + select_preview.selected_operation)
        write_autotest_report('[自检/ED] ' + describe_window_region(select_preview))
        if not window_offscreen:
            # 窗口摆在桌面上时，连合成后的真实画面一起抓一张，看玻璃外面到底还白不白
            current_screen = select_preview.screen()
            if current_screen is not None:
                top_left = select_preview.mapToGlobal(QPoint(0, 0))
                composited = current_screen.grabWindow(
                    0, top_left.x(), top_left.y(), select_preview.width(), select_preview.height(),
                )
                composited.save(os.path.join(temp_directory, 'autotest_onscreen.png'))
                write_autotest_report('[自检/ED] 合成层截图 autotest_onscreen.png ' + str(composited.width()) + ' x ' + str(composited.height()))

    QTimer.singleShot(1400, grab_select_preview)
    QTimer.singleShot(2400, select_preview.fade_out_and_close)
    QTimer.singleShot(3000, app.quit)
elif autotest_running:
    run_autotest()
else:
    select_view = mode_select_window(show_level)
    opened_windows.append(select_view)
    select_view.show()

exit_code = app.exec()
remove_temp_packages()
sys.exit(exit_code)