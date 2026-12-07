import csv
import io
import itertools
import json
import html
import random
import time
from dataclasses import dataclass, field

import streamlit as st
import sympy as sp

x = sp.Symbol('x')
LEVELS = ['Nhận biết', 'Thông hiểu', 'Vận dụng', 'Vận dụng cao']
FORMULAS = [
    r'(A+B)^2=A^2+2AB+B^2', r'(A-B)^2=A^2-2AB+B^2',
    r'A^2-B^2=(A-B)(A+B)', r'(A+B)^3=A^3+3A^2B+3AB^2+B^3',
    r'(A-B)^3=A^3-3A^2B+3AB^2-B^3',
    r'A^3+B^3=(A+B)(A^2-AB+B^2)',
    r'A^3-B^3=(A-B)(A^2+AB+B^2)',
]
CATALOG = {
    'Tính giá trị biểu thức': [
        'Thay số vào biểu thức bậc nhất', 'Thay số vào đa thức',
        'Thay số có dấu ngoặc', 'Thu gọn rồi tính',
        'Tính nhanh bằng hằng đẳng thức',
    ],
    'Rút gọn biểu thức': [
        'Cộng trừ hạng tử đồng dạng', 'Bỏ ngoặc và thu gọn',
        'Nhân đơn thức với đa thức', 'Nhân hai đa thức',
        'Bình phương một tổng', 'Bình phương một hiệu',
        'Hiệu hai bình phương', 'Lập phương một tổng',
        'Lập phương một hiệu', 'Tổng hai lập phương',
        'Hiệu hai lập phương', 'Phối hợp hai hằng đẳng thức',
        'Thu gọn biểu thức nhiều bước',
    ],
    'Phân tích đa thức thành nhân tử': [
        'Đặt nhân tử chung', 'Nhân tử chung nhiều hạng tử',
        'Hiệu hai bình phương', 'Bình phương hoàn chỉnh',
        'Tổng hai lập phương', 'Hiệu hai lập phương',
        'Nhóm hạng tử', 'Phối hợp nhân tử chung và hằng đẳng thức',
        'Phối hợp nhiều bước',
    ],
    'Phân thức đại số': [
        'Điều kiện xác định mẫu bậc nhất',
        'Điều kiện xác định mẫu tích', 'Rút gọn nhân tử chung',
        'Rút gọn bằng hằng đẳng thức', 'Cộng cùng mẫu',
        'Trừ cùng mẫu', 'Cộng khác mẫu', 'Nhân hai phân thức',
        'Chia hai phân thức',
    ],
}
# Cấp độ là nhãn thiết kế ban đầu, cần được thẩm định sư phạm.
LEVEL_MAP = {
    'Thay số vào biểu thức bậc nhất': [0],
    'Thay số vào đa thức': [1],
    'Thay số có dấu ngoặc': [1],
    'Thu gọn rồi tính': [1, 2, 3],
    'Tính nhanh bằng hằng đẳng thức': [1],
    'Cộng trừ hạng tử đồng dạng': [0, 1],
    'Bỏ ngoặc và thu gọn': [1, 2],
    'Nhân đơn thức với đa thức': [0, 1],
    'Nhân hai đa thức': [1, 2],
    'Bình phương một tổng': [0, 1, 2],
    'Bình phương một hiệu': [0, 1, 2],
    'Hiệu hai bình phương': [0, 1, 2],
    'Lập phương một tổng': [1, 2],
    'Lập phương một hiệu': [1, 2],
    'Tổng hai lập phương': [1, 2],
    'Hiệu hai lập phương': [1, 2],
    'Phối hợp hai hằng đẳng thức': [2, 3],
    'Thu gọn biểu thức nhiều bước': [2, 3],
    'Đặt nhân tử chung': [0, 1],
    'Nhân tử chung nhiều hạng tử': [1, 2],
    'Bình phương hoàn chỉnh': [1, 2],
    'Nhóm hạng tử': [1, 2],
    'Phối hợp nhân tử chung và hằng đẳng thức': [2, 3],
    'Phối hợp nhiều bước': [2, 3],
    'Điều kiện xác định mẫu bậc nhất': [0],
    'Điều kiện xác định mẫu tích': [1, 2],
    'Rút gọn nhân tử chung': [0, 1],
    'Rút gọn bằng hằng đẳng thức': [1, 2],
    'Cộng cùng mẫu': [0, 1],
    'Trừ cùng mẫu': [0, 1],
    'Cộng khác mẫu': [1, 2],
    'Nhân hai phân thức': [1, 2],
    'Chia hai phân thức': [2, 3],
}

# Single-level templates have one structural variant. Ratings still require teacher review.
STRUCTURAL_LEVELS = {
    'Cộng trừ hạng tử đồng dạng',
    'Bỏ ngoặc và thu gọn', 'Nhân đơn thức với đa thức', 'Nhân hai đa thức',
    'Bình phương một tổng', 'Bình phương một hiệu', 'Hiệu hai bình phương',
    'Lập phương một tổng', 'Lập phương một hiệu', 'Tổng hai lập phương',
    'Hiệu hai lập phương', 'Điều kiện xác định mẫu tích', 'Cộng khác mẫu',
}


def levels_for(group, kind):
    levels = LEVEL_MAP[kind]
    if group == 'Tính giá trị biểu thức' and kind == 'Thu gọn rồi tính':
        return levels
    if group == 'Phân tích đa thức thành nhân tử' and kind == 'Hiệu hai bình phương':
        return [0, 2]
    if group == 'Phân thức đại số' and kind == 'Điều kiện xác định mẫu bậc nhất':
        return [0, 1]
    if kind not in STRUCTURAL_LEVELS or group == 'Phân tích đa thức thành nhân tử':
        return levels[-1:] if levels[-1] == 3 else levels[:1]
    if len(levels) == 3:
        return [levels[0], levels[-1]]
    return levels


@dataclass
class Exercise:
    question: str
    hint: str
    steps: list
    original: sp.Expr
    result: sp.Expr
    forbidden: tuple = ()
    structure: str = ''
    input_value: int | None = None
    explanations: dict[str, str] = field(default_factory=dict)
    denominators: tuple = ()
    divisor_numerator: sp.Expr | None = None


def latex(v):
    return sp.latex(v, order='lex')


def add(*terms):
    return sp.Add(*terms, evaluate=False)


def mul(*terms):
    return sp.Mul(*terms, evaluate=False)


def div(a, b):
    return sp.Mul(a, sp.Pow(b, -1, evaluate=False), evaluate=False)


def polynomial_form(expr):
    # Rebuild the polynomial so Add(..., evaluate=False) stays confined to display.
    return sp.Poly(expr.doit(), x).as_expr()


def collect_like_terms(terms):
    coefficients = {}
    for term in terms:
        for (power,), coefficient in sp.Poly(term.doit(), x).terms():
            if coefficient:
                coefficients.setdefault(power, []).append(coefficient)
    if all(len(values) == 1 for values in coefficients.values()):
        return None

    pieces = []
    for power, values in sorted(coefficients.items(), reverse=True):
        if len(values) > 1:
            signed_sum = ''.join(
                ('+' if index and value > 0 else '') + latex(value)
                for index, value in enumerate(values)
            )
            piece = rf'\left({signed_sum}\right)' + (latex(x**power) if power else '')
        else:
            piece = latex(values[0] * x**power)
        pieces.append(('+' if pieces and not piece.startswith('-') else '') + piece)
    return 'P=' + ''.join(pieces)


def make(group, kind, level, p):
    a, b, c, d = p
    A = x if level <= 1 else a*x+b
    B = sp.Integer(b) if level <= 1 else c*x+d
    if group == 'Rút gọn biểu thức' and kind in (
            'Bình phương một tổng', 'Bình phương một hiệu',
            'Hiệu hai bình phương', 'Lập phương một tổng',
            'Lập phương một hiệu', 'Tổng hai lập phương',
            'Hiệu hai lập phương') and level <= 1:
        A = a*x
    hint = 'Áp dụng các phép biến đổi đại số phù hợp.'
    denominators = ()
    divisor_numerator = None
    intermediate = []
    explanations = {}

    def explain(message, expression):
        intermediate.append(expression)
        explanations[expression] = message

    if group == 'Tính giá trị biểu thức':
        value = -d if level >= 2 else d
        if kind == 'Thu gọn rồi tính' and level == 3:
            # Giữ c(x-d) khác 0 tại giá trị thay x=-d (d >= 1).
            # Tránh câu mức cao tự mất một hạng tử khi x=d.
            value = -d
        elif kind == 'Thu gọn rồi tính':
            value = -d if (a + b + c + d) % 2 else d
        if kind == 'Thay số vào biểu thức bậc nhất':
            original = add(a*x, b)
        elif kind == 'Thay số vào đa thức':
            original = add(a*x**2, -b*x, c)
        elif kind == 'Thay số có dấu ngoặc':
            original = add(a*(x+b)**2, -c*(x-d))
        elif kind == 'Thu gọn rồi tính':
            if level == 1:
                original = add(a*x+b, c*x-d)
            elif level == 2:
                original = add((a*x+b)*(x+c), -a*x**2, d)
                explain('Nhân đa thức, rồi triệt tiêu các hạng tử bậc hai.',
                        rf'P={latex(a*x**2 + (a*c+b)*x + b*c - a*x**2 + d)}')
            else:
                original = add((a*x+b)**2, -(a*x-b)**2, c*(x-d))
                explain('Dùng hiệu hai bình phương trước khi phân phối và thu gọn.',
                        rf'P={latex(4*a*b*x + c*(x-d))}')
        else:
            original = add((a*x+b)**2, -(a*x-b)**2)
        reduced = polynomial_form(original)
        if kind == 'Tính nhanh bằng hằng đẳng thức':
            u, v = a*x+b, a*x-b
            explain('Dùng hiệu hai bình phương để tính nhanh.',
                    rf'P=\left[{latex(u)}-\left({latex(v)}\right)\right]'
                    rf'\left[{latex(u)}+\left({latex(v)}\right)\right]')
        if kind in ('Thu gọn rồi tính', 'Tính nhanh bằng hằng đẳng thức'):
            explain('Thu gọn biểu thức trước khi thay số.', rf'P={latex(reduced)}')
            to_evaluate = reduced
        else:
            to_evaluate = original
        substituted = sp.latex(to_evaluate, order='lex', symbol_names={x: rf'\left({value}\right)'})
        explain(f'Thay x = {value} vào biểu thức.', rf'P={substituted}')
        result = sp.simplify(reduced.subs(x, value))
        steps = list(dict.fromkeys([*intermediate, rf'P={latex(result)}']))
        hint = 'Thu gọn nếu cần, sau đó thay giá trị của x và tính theo đúng thứ tự phép toán.'
        return Exercise(f'Tính giá trị $P={latex(original)}$ khi $x={value}$.',
                        hint, steps, original, result, structure=kind, input_value=value,
                        explanations=explanations)

    if group == 'Rút gọn biểu thức':
        if kind == 'Cộng trừ hạng tử đồng dạng':
            original = add(a*x**2, b*x, -c*x**2, d*x) if level else add(a*x, b*x, -c*x)
            hint = 'Nhóm các hạng tử đồng dạng và cộng trừ các hệ số.'
        elif kind == 'Bỏ ngoặc và thu gọn':
            terms = [a*(x+b), -c*(x-d)]
            if level >= 2:
                terms.append(b*x)
            original = add(*terms)
            hint = 'Bỏ ngoặc đúng dấu rồi thu gọn.'
        elif kind == 'Nhân đơn thức với đa thức':
            terms = [b*x, c]
            if level:
                terms.append(d*x**2)
            original = mul(a*x, add(*terms))
            hint = 'Nhân đơn thức với từng hạng tử trong ngoặc.'
            products = '+'.join(rf'{latex(a*x)}\cdot {latex(term)}' for term in reversed(terms))
            explain(hint, rf'P={products}')
        elif kind == 'Nhân hai đa thức':
            left = add(a*x**2, b*x, d) if level == 2 else add(a*x, b)
            right = add(x, c)
            original = mul(left, right)
            distributed = add(*(term * other for term in left.args for other in right.args))
            explain('Nhân từng hạng tử của hai đa thức.', rf'P={latex(distributed)}')
            grouped = collect_like_terms(distributed.args)
            if grouped:
                explain('Nhóm các hạng tử cùng bậc.', grouped)
            hint = 'Nhân mỗi hạng tử của đa thức thứ nhất với đa thức thứ hai.'
        elif kind == 'Bình phương một tổng':
            original = sp.Pow(add(A, B), 2, evaluate=False)
            hint = 'Áp dụng bình phương của một tổng.'
        elif kind == 'Bình phương một hiệu':
            original = sp.Pow(add(A, -B), 2, evaluate=False)
            hint = 'Áp dụng bình phương của một hiệu.'
        elif kind == 'Hiệu hai bình phương':
            original = mul(add(A, -B), add(A, B))
            hint = 'Áp dụng tích của tổng và hiệu.'
        elif kind == 'Lập phương một tổng':
            original = sp.Pow(add(A, B), 3, evaluate=False)
            hint = 'Áp dụng lập phương của một tổng.'
        elif kind == 'Lập phương một hiệu':
            original = sp.Pow(add(A, -B), 3, evaluate=False)
            hint = 'Áp dụng lập phương của một hiệu.'
        elif kind == 'Tổng hai lập phương':
            original = mul(add(A, B), add(A**2, -A*B, B**2))
            hint = 'Áp dụng công thức tổng hai lập phương theo chiều khai triển.'
        elif kind == 'Hiệu hai lập phương':
            original = mul(add(A, -B), add(A**2, A*B, B**2))
            hint = 'Áp dụng công thức hiệu hai lập phương theo chiều khai triển.'
        elif kind == 'Phối hợp hai hằng đẳng thức':
            original = add((a*x+b)**2, -(a*x-b)**2, (x+c)**2)
            hint = 'Nhận dạng hiệu hai bình phương rồi khai triển bình phương còn lại.'
        else:
            original = add((a*x+b)*(x+c), -(a*x-c)*(x-d), b*(x+d))
            hint = 'Nhân đa thức, bỏ ngoặc và thu gọn các hạng tử đồng dạng.'
        identities = {
            'Bình phương một tổng': r'{u}^2+2\cdot{u}\cdot{v}+{v}^2',
            'Bình phương một hiệu': r'{u}^2-2\cdot{u}\cdot{v}+{v}^2',
            'Hiệu hai bình phương': r'{u}^2-{v}^2',
            'Lập phương một tổng': r'{u}^3+3\cdot{u}^2\cdot{v}+3\cdot{u}\cdot{v}^2+{v}^3',
            'Lập phương một hiệu': r'{u}^3-3\cdot{u}^2\cdot{v}+3\cdot{u}\cdot{v}^2-{v}^3',
            'Tổng hai lập phương': r'{u}^3+{v}^3',
            'Hiệu hai lập phương': r'{u}^3-{v}^3',
        }
        if kind in identities:
            u = rf'\left({latex(A)}\right)' if A.is_Add else latex(A)
            v = rf'\left({latex(B)}\right)' if B.is_Add else latex(B)
            hint = (f'Xác định A = {latex(A)}, B = {latex(B)}. '
                    f'{hint} Sau đó tính từng hạng tử, nhóm các hạng tử đồng dạng và thu gọn.')
            explain('Xác định hai biểu thức A, B và thay vào hằng đẳng thức.',
                    'P=' + identities[kind].format(u=u, v=v))
            if kind == 'Bình phương một hiệu':
                difference = sp.expand(A - B)
                explain('Nhận ra A² − 2AB + B² = (A − B)²; tính A − B trước.',
                        rf'P=\left({u}-{v}\right)^2')
                explain('Bỏ ngoặc và thu gọn hiệu trong dấu bình phương.',
                        rf'P=\left({latex(difference)}\right)^2')
            else:
                identity_terms = {
                    'Bình phương một tổng': [A**2, 2*A*B, B**2],
                    'Hiệu hai bình phương': [A**2, -B**2],
                    'Lập phương một tổng': [A**3, 3*A**2*B, 3*A*B**2, B**3],
                    'Lập phương một hiệu': [A**3, -3*A**2*B, 3*A*B**2, -B**3],
                    'Tổng hai lập phương': [A**3, B**3],
                    'Hiệu hai lập phương': [A**3, -B**3],
                }[kind]
                expanded_terms = [sp.expand(term) for term in identity_terms]
                explain('Tính từng lũy thừa và tích trong công thức.',
                        rf'P={latex(add(*expanded_terms))}')
                grouped = collect_like_terms(expanded_terms)
                if grouped:
                    explain('Gom các hạng tử cùng bậc rồi cộng trừ hệ số.', grouped)
        elif kind == 'Phối hợp hai hằng đẳng thức':
            explain(hint, rf'P={latex(4*a*b*x)} + \left({latex(x+c)}\right)^2')
        elif kind in ('Bỏ ngoặc và thu gọn', 'Thu gọn biểu thức nhiều bước'):
            expanded = add(*(term for part in original.args
                             for term in sp.Add.make_args(polynomial_form(part))))
            explain('Khai triển từng tích, giữ đúng dấu của các hạng tử.', rf'P={latex(expanded)}')
        result = polynomial_form(original)
        if isinstance(original, sp.Add):
            grouped = collect_like_terms(original.args)
            if grouped:
                explain('Nhóm các hạng tử đồng dạng rồi tính hệ số.', grouped)
        steps = list(dict.fromkeys([*intermediate, rf'P={latex(result)}']))
        return Exercise(f'Rút gọn $P={latex(original)}$.', hint, steps,
                        original, result, structure=kind, explanations=explanations)

    if group == 'Phân tích đa thức thành nhân tử':
        if kind == 'Đặt nhân tử chung':
            factored = mul(a*x, add(b*x, c))
            hint = (f'Mỗi hạng tử đều chứa {latex(a*x)}. Chia lần lượt từng hạng tử '
                    f'cho {latex(a*x)}, viết các thương vào ngoặc rồi kiểm tra bằng cách nhân trở lại.')
        elif kind == 'Nhân tử chung nhiều hạng tử':
            factored = mul(a*x, add(b*x**2, c*x, d))
            hint = (f'Cả ba hạng tử đều chứa {latex(a*x)}. Đưa nhân tử này ra ngoài ngoặc, '
                    'giữ trong ngoặc các thương của từng hạng tử rồi nhân lại để kiểm tra.')
        elif kind == 'Hiệu hai bình phương':
            base, other = (a*x+b, c) if level >= 2 else (a*x, b)
            factored = mul(add(base, -other), add(base, other))
            hint = 'Nhận dạng hiệu hai bình phương.'
        elif kind == 'Bình phương hoàn chỉnh':
            factored = sp.Pow(add(a*x, b), 2, evaluate=False)
            hint = 'Nhận dạng tam thức bình phương hoàn chỉnh.'
        elif kind == 'Tổng hai lập phương':
            factored = mul(add(a*x, b), add(a*a*x*x, -a*b*x, b*b))
            hint = 'Nhận dạng tổng hai lập phương.'
        elif kind == 'Hiệu hai lập phương':
            factored = mul(add(a*x, -b), add(a*a*x*x, a*b*x, b*b))
            hint = 'Nhận dạng hiệu hai lập phương.'
        elif kind == 'Nhóm hạng tử':
            factored = mul(add(a*x, b), add(x, c))
            hint = 'Nhóm các hạng tử để xuất hiện cùng một nhân tử.'
        elif kind == 'Phối hợp nhân tử chung và hằng đẳng thức':
            factored = mul(a*x, add(x, -b), add(x, b))
            hint = 'Đặt nhân tử chung, sau đó áp dụng hiệu hai bình phương.'
        else:
            factored = mul(a, add(x, -b), add(x, b), add(x, c))
            hint = 'Nhóm hoặc đặt nhân tử chung rồi tiếp tục phân tích bằng hằng đẳng thức.'
        original = polynomial_form(factored)
        result = sp.factor(original)
        ax = latex(a*x)
        if kind in ('Hiệu hai bình phương', 'Bình phương hoàn chỉnh',
                    'Tổng hai lập phương', 'Hiệu hai lập phương'):
            if kind == 'Hiệu hai bình phương' and level >= 2:
                square = rf'\left({latex(a*x+b)}\right)^2'
                square_other = c
            else:
                square = rf'\left({ax}\right)^2' if a != 1 else 'x^2'
                square_other = b
            cube = rf'\left({ax}\right)^3' if a != 1 else 'x^3'
            forms = {
                'Hiệu hai bình phương': rf'{square}-{square_other}^2',
                'Bình phương hoàn chỉnh': rf'{square}+2\cdot {ax}\cdot {b}+{b}^2',
                'Tổng hai lập phương': rf'{cube}+{b}^3',
                'Hiệu hai lập phương': rf'{cube}-{b}^3',
            }
            explain(hint, 'P=' + forms[kind])
        elif kind == 'Nhóm hạng tử':
            explain('Tách hạng tử bậc nhất rồi nhóm thành hai cặp.',
                    rf'P=\left({latex(a*x**2+a*c*x)}\right)'
                    rf'+\left({latex(b*x+b*c)}\right)')
            explain('Đặt nhân tử riêng ở từng nhóm để thấy cùng một nhân tử.',
                    rf'P={ax}\left({latex(x+c)}\right)+{b}\left({latex(x+c)}\right)')
        elif kind == 'Phối hợp nhân tử chung và hằng đẳng thức':
            explain('Đặt nhân tử chung rồi nhận dạng hiệu hai bình phương.',
                    rf'P={ax}\left(x^2-{b}^2\right)')
        elif kind == 'Phối hợp nhiều bước':
            linear = latex(x+c)
            explain('Tách hạng tử rồi nhóm để xuất hiện nhân tử chung.',
                    rf'P={latex(a*x**2)}\left({linear}\right)'
                    rf'-{a*b*b}\left({linear}\right)')
            explain('Đặt nhân tử chung và nhận dạng hiệu hai bình phương.',
                    rf'P={a}\left({linear}\right)\left(x^2-{b}^2\right)')
        explain(hint if not intermediate else 'Viết đa thức dưới dạng tích theo các bước vừa nhận dạng.',
                rf'P={latex(factored)}')
        if factored.doit() != result:
            explain('Phân tích tiếp hoặc rút nhân tử số trong các thừa số.', rf'P={latex(result)}')
        steps = list(dict.fromkeys(intermediate))
        return Exercise(f'Phân tích $P={latex(original)}$ thành nhân tử.',
                        hint, steps, original, result, structure=kind, explanations=explanations)

    # Phân thức: lưu riêng các giá trị bị loại trước khi khử nhân tử.
    if kind == 'Điều kiện xác định mẫu bậc nhất':
        den = a*x-b if level >= 1 else x-b
        original = div(c if level >= 1 else a, den)
        denominators = (den,)
        result = sp.cancel(original)
        hint = 'Mẫu thức phải khác 0.'
    elif kind == 'Điều kiện xác định mẫu tích':
        den = (x-b)*(x+c) if level == 1 else (x-b)*(x+c)*(x+d)
        original = div(a, den)
        denominators = (den,)
        result = sp.cancel(original)
        hint = 'Cho từng nhân tử ở mẫu khác 0.'
    elif kind == 'Rút gọn nhân tử chung':
        num, den = a*x*(x+b), a*x
        original = div(sp.expand(num), sp.expand(den))
        denominators = (den,)
        result = sp.cancel(num/den)
        intermediate.append(rf'A={latex(div(mul(a*x, x+b), den))}')
        hint = 'Phân tích tử và mẫu, khử nhân tử chung nhưng không quên điều kiện xác định.'
    elif kind == 'Rút gọn bằng hằng đẳng thức':
        num, den = (a*x)**2-b*b, a*x-b
        original = div(sp.expand(num), den)
        denominators = (den,)
        result = sp.cancel(num/den)
        intermediate.append(rf'A={latex(div(mul(a*x-b, a*x+b), den))}')
        hint = 'Phân tích hiệu hai bình phương rồi rút gọn.'
    elif kind in ('Cộng cùng mẫu', 'Trừ cùng mẫu'):
        den = x+b
        sgn = 1 if kind == 'Cộng cùng mẫu' else -1
        original = add(div(a, den), div(sgn*c, den))
        operation = '+' if sgn == 1 else '-'
        shown_original = (rf'\frac{{{a}}}{{{latex(den)}}}'
                          rf' {operation} \frac{{{c}}}{{{latex(den)}}}')
        denominators = (den,)
        result = sp.cancel((a+sgn*c)/den)
        numerator = f'{a}{"+" if sgn == 1 else "-"}{c}'
        intermediate.append(rf'A=\frac{{{numerator}}}{{{latex(den)}}}')
        hint = 'Giữ nguyên mẫu, cộng hoặc trừ các tử thức.'
    elif kind == 'Cộng khác mẫu':
        if b == d:
            raise ValueError('Hai mẫu phải khác nhau.')
        den1, den2 = x+b, x+d
        if level == 2:
            den2 *= x-c
        original = add(div(a, den1), div(c, den2))
        shown_original = (rf'\frac{{{a}}}{{{latex(den1)}}}'
                          rf'+\frac{{{c}}}{{{latex(den2)}}}')
        denominators = (den1, den2)
        numerator = add(a*den2, c*den1)
        intermediate.append(rf'A={latex(div(numerator, mul(den1, den2)))}')
        expanded_numerator = sp.expand(numerator)
        expanded_step = rf'A={latex(div(expanded_numerator, mul(den1, den2)))}'
        if expanded_step != intermediate[-1]:
            intermediate.append(expanded_step)
            explanations[expanded_step] = 'Khai triển rồi cộng các tử thức, giữ nguyên mẫu chung.'
        result = sp.cancel(a/den1+c/den2)
        hint = 'Quy đồng mẫu rồi cộng tử thức.'
    elif kind == 'Nhân hai phân thức':
        original = mul(div(a*x, x+b), div(x+b, x+c))
        denominators = (x+b, x+c)
        result = sp.cancel(a*x/(x+c))
        intermediate.append(rf'A={latex(div(mul(a*x, x+b), mul(x+b, x+c)))}')
        hint = 'Nhân tử với tử, mẫu với mẫu; phân tích nhân tử và rút gọn.'
        shown_original = rf'\frac{{{latex(a*x)}}}{{{latex(x+b)}}} \times \frac{{{latex(x+b)}}}{{{latex(x+c)}}}'
    else:  # Chia hai phân thức
        # (ax/(x+b)) : ((x+c)/(x+d)); phân thức chia khác 0.
        original = mul(div(a*x, x+b), sp.Pow(div(x+c, x+d), -1, evaluate=False))
        denominators = (x+b, x+d)
        divisor_numerator = x+c
        result = sp.cancel(a*x*(x+d)/((x+b)*(x+c)))
        intermediate.extend([
            rf'A=\frac{{{latex(a*x)}}}{{{latex(x+b)}}} \times \frac{{{latex(x+d)}}}{{{latex(x+c)}}}',
            rf'A={latex(div(mul(a*x, x+d), mul(x+b, x+c)))}',
        ])
        hint = 'Xác định điều kiện, nhân với phân thức nghịch đảo rồi rút gọn.'
        shown_original = rf'\frac{{{latex(a*x)}}}{{{latex(x+b)}}} \div \frac{{{latex(x+c)}}}{{{latex(x+d)}}}'

    restriction_polynomials = denominators
    if divisor_numerator is not None:
        restriction_polynomials += (divisor_numerator,)
    roots = {root for polynomial in restriction_polynomials for root in sp.solve(polynomial, x)}
    forbidden = tuple(sorted(roots, key=sp.default_sort_key))
    conditions = r',\ '.join(r'x\ne ' + latex(v) for v in forbidden)
    displayed = (shown_original if kind in ('Cộng cùng mẫu', 'Trừ cùng mẫu',
                                           'Cộng khác mẫu', 'Nhân hai phân thức',
                                           'Chia hai phân thức') else latex(original))
    factors = tuple(dict.fromkeys(factor for poly in restriction_polynomials
                                  for factor, _ in sp.factor_list(poly, x)[1]))
    requirements = [latex(poly) + r'\ne 0' for poly in factors]
    domain_step = r',\ '.join(requirements)
    explanations[domain_step] = ('Các mẫu thức phải khác 0.'
                                 if divisor_numerator is None else
                                 'Các mẫu thức phải khác 0 và phân thức chia phải khác 0.')
    conclusion_step = r'\Longrightarrow ' + conditions
    explanations[conclusion_step] = 'Giải từng điều kiện ở mẫu để tìm các giá trị x phải loại trừ.'
    steps = [domain_step, conclusion_step]
    find_domain = kind.startswith('Điều kiện')
    if not find_domain:
        if intermediate:
            explanations[intermediate[0]] = hint
        final_step = rf'A={latex(result)}'
        explanations.setdefault(final_step, 'Rút gọn biểu thức sau khi thực hiện phép tính; điều kiện xác định vẫn giữ như trên.')
        steps = list(dict.fromkeys([*steps, *intermediate, final_step]))
    verb = 'Tìm điều kiện xác định của' if find_domain else 'Rút gọn'
    return Exercise(f'{verb} $A={displayed}$.', hint, steps, original, result,
                    forbidden, kind, denominators=denominators,
                    divisor_numerator=divisor_numerator, explanations=explanations)


def verify(ex, group):
    if not ex.question or not ex.steps:
        return False
    if group == 'Tính giá trị biểu thức':
        return (ex.input_value is not None and ex.result.is_finite is True
                and sp.simplify(ex.original.subs(x, ex.input_value) - ex.result) == 0)
    if group == 'Phân thức đại số':
        if not ex.denominators:
            return False
        restrictions = ex.denominators
        if ex.divisor_numerator is not None:
            restrictions += (ex.divisor_numerator,)
        expected = set()
        for polynomial in restrictions:
            poly = sp.Poly(polynomial, x)
            if poly.is_zero:
                return False
            expected.update(poly.real_roots())
        result_denominator = sp.fraction(sp.cancel(ex.result))[1]
        if set(ex.forbidden) != expected or not set(sp.Poly(result_denominator, x).real_roots()) <= expected:
            return False
    return sp.cancel(ex.original - ex.result) == 0


def parameters_allowed(group, kind, level, prefix):
    if (group == 'Phân tích đa thức thành nhân tử'
            and kind == 'Hiệu hai bình phương' and level == 2
            and len(prefix) >= 3):
        return prefix[1] != prefix[2]
    if group == 'Phân thức đại số':
        if kind == 'Điều kiện xác định mẫu bậc nhất' and level == 1 and prefix:
            return prefix[0] != 1
        if kind == 'Điều kiện xác định mẫu tích' and level == 2 and len(prefix) == 4:
            return prefix[2] != prefix[3]
        if kind == 'Nhân hai phân thức' and len(prefix) == 4:
            return prefix[1] != prefix[2]
    if group == 'Phân thức đại số' and kind == 'Cộng khác mẫu':
        if len(prefix) == 4 and prefix[1] == prefix[3]:
            return False
    if (group == 'Rút gọn biểu thức' and level >= 2
            and kind in ('Bình phương một hiệu', 'Lập phương một hiệu',
                         'Hiệu hai bình phương', 'Hiệu hai lập phương')
            and len(prefix) == 4):
        return prefix[:2] != prefix[2:]
    return True


def param_iterator(m, method, counters, group, kind, level, rng=None):
    domains = [list(range(1, m+1)) for _ in range(4)]
    if rng is not None:
        for domain in domains:
            rng.shuffle(domain)
    if method == 'Tuần tự':
        yield from itertools.product(*domains)
        return

    # Fix b and d first for the different-denominator template, before a and c.
    different_denominators = group == 'Phân thức đại số' and kind == 'Cộng khác mẫu'
    if different_denominators:
        domains = [domains[i] for i in (1, 3, 0, 2)]

    def walk(prefix):
        counters['nodes'] += 1
        if len(prefix) == 4:
            if different_denominators:
                b, d, a, c = prefix
                yield a, b, c, d
            else:
                yield prefix
            return
        for value in domains[len(prefix)]:
            next_prefix = prefix + (value,)
            if different_denominators:
                rejected = len(next_prefix) == 2 and next_prefix[0] == next_prefix[1]
            else:
                rejected = not parameters_allowed(group, kind, level, next_prefix)
            if rejected:
                counters['pruned'] += m ** (4 - len(next_prefix))
            else:
                yield from walk(next_prefix)

    yield from walk(())


def outcome_key(ex, group, kind):
    if group == 'Phân thức đại số':
        restrictions = tuple(sp.srepr(root) for root in ex.forbidden)
        if kind.startswith('Điều kiện xác định'):
            return restrictions
        return (sp.srepr(sp.cancel(ex.result)), restrictions)
    return sp.srepr(ex.result)


def generate(group, kind, level, m, quantity, method='Tuần tự', seed=None,
             exhaustive=False, question_keys=None, outcome_keys=None):
    start = time.perf_counter()
    rng = random.Random(seed)
    counters = {'nodes': 0, 'pruned': 0}
    seen = set()
    chosen = []
    checked = built = valid = duplicates = failed = 0
    if not exhaustive and group == 'Tính giá trị biểu thức':
        # Shuffle whole tuples so a small worksheet changes the expression,
        # instead of varying only the substitution value first.
        candidates = list(itertools.product(range(1, m + 1), repeat=4))
        rng.shuffle(candidates)
        iterator = iter(candidates)
    else:
        iterator = param_iterator(m, method, counters, group, kind, level,
                                  None if exhaustive else rng)
    for params in iterator:
        checked += 1
        if not parameters_allowed(group, kind, level, params):
            continue
        built += 1
        ex = make(group, kind, level, params)
        if not verify(ex, group):
            failed += 1
            continue
        valid += 1
        if outcome_keys is not None:
            outcome_keys.add(outcome_key(ex, group, kind))
        if ex.question in seen:
            duplicates += 1
            continue
        seen.add(ex.question)
        if len(chosen) < quantity:
            chosen.append(ex)
        if len(chosen) >= quantity and not exhaustive:
            break
    if question_keys is not None:
        question_keys.update(seen)
    stats = {
        'Bộ tham số đã xét': checked,
        'Bộ loại trước khi dựng': checked - built + counters['pruned'],
        'Bộ bỏ qua nhờ cắt nhánh': counters['pruned'],
        'Bài đã dựng': built,
        'Bài không qua kiểm định': failed,
        'Bài hợp lệ': valid,
        'Đề trùng đã loại': duplicates,
        'Số đề khác nhau': len(seen),
        'Số đề hiển thị': len(chosen),
        'Không gian tham số': m**4,
        'Đã xét hết miền': checked + counters['pruned'] == m**4,
        'Nút đệ quy': counters['nodes'] if method != 'Tuần tự' else None,
        'Thời gian (giây)': round(time.perf_counter()-start, 5),
    }
    return chosen, stats


def show_exercise(ex, i, group, kind, level):
    with st.container(border=True, key=f'exercise_{i}_level_{level}'):
        st.markdown(f'<span class="exercise-label">Bài {i:02d}</span>', unsafe_allow_html=True)
        st.caption(f'{group} · {kind} · {LEVELS[level]}')
        st.markdown(ex.question)
        with st.expander('Gợi ý', icon=':material/lightbulb:'):
            st.write(ex.hint)
        with st.expander('Lời giải', icon=':material/format_list_numbered:'):
            for step in ex.steps:
                if explanation := ex.explanations.get(step):
                    st.write(explanation)
                st.latex(step)


def csv_bytes(rows):
    if not rows:
        return b''
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=list(rows[0]))
    writer.writeheader()
    writer.writerows(rows)
    return buffer.getvalue().encode('utf-8-sig')


def exercise_features(group, kind, ex):
    """Observable features for review, not a validated difficulty score."""
    numerator, denominator = sp.fraction(sp.together(ex.original))
    degree = max(sp.Poly(numerator, x).degree(),
                 sp.Poly(denominator, x).degree())
    skills = {
        'Tính giá trị biểu thức': ['thay số', 'thứ tự phép tính'],
        'Rút gọn biểu thức': ['khai triển', 'thu gọn'],
        'Phân tích đa thức thành nhân tử': ['nhận dạng cấu trúc', 'phân tích nhân tử'],
        'Phân thức đại số': ['điều kiện xác định', 'biến đổi phân thức'],
    }[group][:]
    for name, skill in [('hằng đẳng thức', 'hằng đẳng thức'),
                        ('Thu gọn rồi tính', 'thu gọn trước khi thay số'),
                        ('Cộng khác mẫu', 'quy đồng mẫu'),
                        ('Chia hai phân thức', 'nghịch đảo phân thức')]:
        if name.lower() in kind.lower():
            skills.append(skill)
    return {
        'Số dòng lời giải': len(ex.steps),
        'Số phép toán trong đề': int(sp.count_ops(ex.original)),
        'Số kỹ năng mô tả': len(skills),
        'Bậc tử/mẫu lớn nhất': degree,
        'Số giá trị loại trừ': len(ex.forbidden),
        'Kỹ năng liên quan': ', '.join(skills),
        'Lý do mức dự kiến': (f'Mẫu {kind}; bậc tối đa {degree}; '
                             f'{len(ex.steps)} dòng lời giải; '
                             f'{len(skills)} kỹ năng mô tả.'),
    }


def exam_html(questions, seed, m, solutions=False):
    """Printable HTML with LaTeX for MathJax in a browser."""
    parts = ['<!doctype html><html lang="vi"><meta charset="utf-8">',
             '<style>body{font:16px "Times New Roman",serif;max-width:850px;margin:35px auto}'
             'section{break-inside:avoid;border-bottom:1px solid #ddd;padding:8px}'
             '@media print{body{margin:0}}</style>',
             '<script>window.MathJax={tex:{inlineMath:[["$","$"]],'
             'displayMath:[["$$","$$"]]}};</script>',
             '<script defer src="https://cdn.jsdelivr.net/npm/mathjax@3/es5/tex-chtml.js"></script>',
             f'<h1>{"Lời giải và đáp án" if solutions else "Đề bài"}</h1>',
             f'<p>Mã đề {seed} · M={m} · {len(questions)} câu</p>']
    for i, (group, kind, level, ex) in enumerate(questions, 1):
        parts.extend([f'<section><h2>Câu {i} ({LEVELS[level]})</h2>',
                      f'<p>{html.escape(ex.question)}</p>'])
        if solutions:
            parts.append(f'<p><b>Gợi ý:</b> {html.escape(ex.hint)}</p>')
            for number, step in enumerate(ex.steps, 1):
                explanation = ex.explanations.get(step, '')
                parts.append(f'<p><b>Bước {number}:</b> {html.escape(explanation)}</p>')
                parts.append(f'<p>$${html.escape(step)}$$</p>')
            answer = exam_answer_latex(ex, group, kind)
            parts.append(f'<p><b>Đáp án:</b> $${html.escape(answer)}$$</p>')
        parts.append('</section>')
    parts.append('</html>')
    return ''.join(parts).encode('utf-8')


def run_experiment(group, kind, m, sample_count=20):
    value_criteria = {
        'Thay số vào biểu thức bậc nhất': {0: 'Thay số trực tiếp'},
        'Thay số vào đa thức': {1: 'Thay số, tính lũy thừa và các hạng tử'},
        'Thay số có dấu ngoặc': {1: 'Thay số, xử lý ngoặc và lũy thừa'},
        'Thu gọn rồi tính': {
            1: 'Gộp hạng tử đồng dạng',
            2: 'Nhân đa thức, triệt tiêu, thu gọn',
            3: 'Hiệu hai bình phương, phân phối, thu gọn',
        },
        'Tính nhanh bằng hằng đẳng thức': {
            1: 'Nhận ra hiệu hai bình phương rồi thay số',
        },
    }
    criteria = (value_criteria[kind] if group == 'Tính giá trị biểu thức'
                else {level: f'Mẫu {kind}, mức {LEVELS[level]}'
                      for level in levels_for(group, kind)})
    if group == 'Phân tích đa thức thành nhân tử' and kind == 'Hiệu hai bình phương':
        criteria = {0: 'Nhận dạng (ax)² - b²',
                    2: 'Nhận dạng (ax+b)² - c²'}
    if group == 'Phân thức đại số' and kind == 'Điều kiện xác định mẫu bậc nhất':
        criteria = {0: 'Mẫu x - b', 1: 'Mẫu ax - b'}
    summary, review = [], []
    for level in levels_for(group, kind):
        outcomes, questions = set(), set()
        _, stats = generate(group, kind, level, m, 0, method='Tuần tự',
                            exhaustive=True, question_keys=questions,
                            outcome_keys=outcomes)
        backtrack_outcomes, backtrack_questions = set(), set()
        _, backtrack_stats = generate(
            group, kind, level, m, 0, method='Quay lui', exhaustive=True,
            question_keys=backtrack_questions, outcome_keys=backtrack_outcomes)
        examples, _ = generate(group, kind, level, m, sample_count,
                               seed=20261203 + level)
        summary.append({
            'Mức dự kiến': LEVELS[level],
            'Đề khác nhau': stats['Số đề khác nhau'],
            'Kết quả toán học khác nhau': len(outcomes),
            'Bài qua kiểm định': stats['Bài hợp lệ'],
            'Bài không qua kiểm định': stats['Bài không qua kiểm định'],
            'Đề trùng': stats['Đề trùng đã loại'],
            'Tỉ lệ đề khác nhau (%)': round(
                100 * stats['Số đề khác nhau'] / stats['Bài hợp lệ'], 1),
            'Không gian tham số': stats['Không gian tham số'],
            'Tuần tự đã xét': stats['Bộ tham số đã xét'],
            'Quay lui đã xét': backtrack_stats['Bộ tham số đã xét'],
            'Bỏ qua nhờ cắt nhánh': backtrack_stats['Bộ bỏ qua nhờ cắt nhánh'],
            'Cùng tập đề': questions == backtrack_questions,
            'Cùng tập kết quả': outcomes == backtrack_outcomes,
            'Tuần tự (giây)': stats['Thời gian (giây)'],
            'Quay lui (giây)': backtrack_stats['Thời gian (giây)'],
            'Nhóm nội dung': group,
            'Dạng bài': kind,
            'Tiêu chí thiết kế': criteria[level],
        })
        for index, ex in enumerate(examples, 1):
            review.append({
                'Mã bài': f'M{level}-{index:02d}',
                'Nhóm nội dung': group,
                'Dạng bài': kind,
                'Mức dự kiến': LEVELS[level],
                'Tiêu chí thiết kế': criteria[level],
                **exercise_features(group, kind, ex),
                'Đề bài': ex.question,
                'Gợi ý': ex.hint,
                'Giá trị x': ex.input_value if ex.input_value is not None else '',
                'Kết quả biểu thức': str(ex.result),
                'Điều kiện loại trừ': ', '.join(map(str, ex.forbidden)),
                'Lời giải LaTeX': ' | '.join(ex.steps),
                'Giải thích từng bước': json.dumps(
                    [ex.explanations.get(step, '') for step in ex.steps],
                    ensure_ascii=False),
                'Kiểm định đáp án và điều kiện': verify(ex, group),
                'Kiểm định từng dòng': 'Chưa tự động kiểm định',
                'Đáp án': ('x khác ' + ', '.join(map(str, ex.forbidden))
                           if kind.startswith('Điều kiện xác định')
                           else str(ex.result)),
                'Mức tự đánh giá': '',
                'Nhận xét khi tự rà soát': '',
            })
    return summary, review


EXAM_BLUEPRINT = [
    ('Tính giá trị biểu thức', 'Thay số vào biểu thức bậc nhất', 0),
    ('Phân thức đại số', 'Điều kiện xác định mẫu bậc nhất', 0),
    ('Tính giá trị biểu thức', 'Thay số vào đa thức', 1),
    ('Rút gọn biểu thức', 'Nhân hai đa thức', 1),
    ('Phân tích đa thức thành nhân tử', 'Nhân tử chung nhiều hạng tử', 1),
    ('Tính giá trị biểu thức', 'Thu gọn rồi tính', 2),
    ('Phân tích đa thức thành nhân tử', 'Hiệu hai bình phương', 2),
    ('Phân thức đại số', 'Cộng khác mẫu', 2),
    ('Rút gọn biểu thức', 'Thu gọn biểu thức nhiều bước', 3),
    ('Phân thức đại số', 'Chia hai phân thức', 3),
]

# Mỗi lượt 10 câu giữ cùng tỉ lệ mức độ nhưng đổi dạng bài.
# Nhờ vậy đề 30 câu không chỉ lặp ba lần cùng một ma trận dạng.
EXAM_BLUEPRINTS = [
    EXAM_BLUEPRINT,
    [
        ('Phân tích đa thức thành nhân tử', 'Đặt nhân tử chung', 0),
        ('Phân thức đại số', 'Cộng cùng mẫu', 0),
        ('Tính giá trị biểu thức', 'Thay số có dấu ngoặc', 1),
        ('Rút gọn biểu thức', 'Bình phương một tổng', 1),
        ('Phân tích đa thức thành nhân tử', 'Nhóm hạng tử', 1),
        ('Rút gọn biểu thức', 'Nhân hai đa thức', 2),
        ('Phân tích đa thức thành nhân tử', 'Phối hợp nhân tử chung và hằng đẳng thức', 2),
        ('Phân thức đại số', 'Nhân hai phân thức', 2),
        ('Tính giá trị biểu thức', 'Thu gọn rồi tính', 3),
        ('Phân tích đa thức thành nhân tử', 'Phối hợp nhiều bước', 3),
    ],
    [
        ('Rút gọn biểu thức', 'Nhân đơn thức với đa thức', 0),
        ('Phân thức đại số', 'Trừ cùng mẫu', 0),
        ('Tính giá trị biểu thức', 'Tính nhanh bằng hằng đẳng thức', 1),
        ('Phân thức đại số', 'Điều kiện xác định mẫu tích', 1),
        ('Phân tích đa thức thành nhân tử', 'Bình phương hoàn chỉnh', 1),
        ('Tính giá trị biểu thức', 'Thu gọn rồi tính', 2),
        ('Rút gọn biểu thức', 'Phối hợp hai hằng đẳng thức', 2),
        ('Phân thức đại số', 'Rút gọn bằng hằng đẳng thức', 2),
        ('Phân tích đa thức thành nhân tử', 'Phối hợp nhiều bước', 3),
        ('Phân thức đại số', 'Chia hai phân thức', 3),
    ],
]


def exam_answer_latex(ex, group, kind):
    if kind.startswith('Điều kiện xác định'):
        return r',\ '.join(r'x\ne ' + latex(root) for root in ex.forbidden)
    result = ('A' if group == 'Phân thức đại số' else 'P') + '=' + latex(ex.result)
    if group == 'Phân thức đại số' and ex.forbidden:
        restrictions = r',\ '.join(r'x\ne ' + latex(root) for root in ex.forbidden)
        result += r'\quad\left(' + restrictions + r'\right)'
    return result


def make_exam(m, seed, quantity=10, shuffle_questions=False):
    if quantity not in (10, 20, 30):
        raise ValueError('Số câu phải là 10, 20 hoặc 30.')
    questions = []
    pools = {}
    used_outcomes = set()
    for index in range(quantity):
        cycle, template_index = divmod(index, 10)
        group, kind, level = EXAM_BLUEPRINTS[cycle][template_index]
        pool_key = (group, kind, level)
        if pool_key not in pools:
            pools[pool_key], _ = generate(
                group, kind, level, m, 30,
                seed=seed + (index + 1) * 1009)
        exercise = next((ex for ex in pools[pool_key]
                         if (group, kind, outcome_key(ex, group, kind))
                         not in used_outcomes), None)
        if exercise is None:
            raise ValueError(f'Không đủ câu khác nhau về kết quả cho dạng {kind} '
                             f'ở mức {LEVELS[level]}. Hãy tăng giới hạn tham số.')
        if not verify(exercise, group):
            raise ValueError(f'Câu {index + 1} không qua kiểm định toán học.')
        used_outcomes.add((group, kind, outcome_key(exercise, group, kind)))
        questions.append((group, kind, level, exercise))
    if len({ex.question for _, _, _, ex in questions}) != len(questions):
        raise ValueError('Bộ đề chứa câu trùng nhau.')
    if shuffle_questions:
        random.Random(seed + 7919).shuffle(questions)
    return questions


def main():
    st.set_page_config(page_title='Biểu thức đại số THCS', page_icon='📐',
                       layout='wide', initial_sidebar_state='auto')
    st.markdown("""
    <style>
    :root {
        --lucky-red: #b4232d;
        --lucky-dark: #6f1823;
        --lucky-soft: #fff0ed;
        --lucky-gold: #f6c86f;
    }
    .stApp { background: #fffaf8; }
    .block-container { max-width: 1120px; padding-top: 3.2rem; padding-bottom: 3rem; }
    .algebra-hero {
        position: relative; overflow: hidden; isolation: isolate;
        padding: clamp(1.8rem, 4vw, 3.4rem); border-radius: 24px;
        background: var(--lucky-red);
        box-shadow: 0 16px 38px rgba(112, 24, 35, .19);
        color: #fff8f4; margin-bottom: 2rem;
    }
    .algebra-hero h1 {
        color: #fff; padding: 0; margin: .4rem 0 .7rem; line-height: 1.12;
        font-size: clamp(1.9rem, 4.2vw, 3.1rem); letter-spacing: -.035em;
    }
    .algebra-hero p { margin: 0; font-size: 1rem; color: #fff1ec; }
    .algebra-eyebrow { display: inline-block; color: #ffe0a0;
        font-size: .76rem; font-weight: 800; letter-spacing: .14em; text-transform: uppercase; }
    .exercise-label { color: var(--lucky-dark); font-size: .8rem; font-weight: 800;
        display: inline-block; padding: .3rem .72rem; border-radius: 999px;
        background: var(--lucky-soft); border: 1px solid #f5d2ca; }
    div[class*="st-key-exercise_"] [data-testid="stVerticalBlockBorderWrapper"] {
        border-radius: 18px; padding: .7rem;
        border: 1px solid #efdcd6; background: #fff;
        box-shadow: 0 5px 18px rgba(92, 33, 31, .055);
    }
    /* Chữ toàn ứng dụng, gồm cả nhãn và các ô nhập của Streamlit. */
    html, body, .stApp, .stApp h1, .stApp h2, .stApp h3,
    .stApp h4, .stApp p, .stApp label,
    .stApp input, .stApp textarea, .stApp button,
    .stApp [data-baseweb="select"], .stApp [data-baseweb="popover"] {
        font-family: "Times New Roman", Times, serif !important;
    }
    [data-testid="stSidebar"] { background: #fff8f5; border-right: 1px solid #efdbd4; }
    /* Key của st.container nằm trên chính phần tử khung ở một số bản Streamlit. */
    [class*="st-key-select_group"], [class*="st-key-select_kind"], [class*="st-key-select_level"] {
        border-radius: 16px !important;
        padding: .65rem .8rem !important;
        margin-bottom: .75rem !important;
    }
    [class*="st-key-select_group"], [class*="st-key-select_group"] [data-testid="stVerticalBlockBorderWrapper"] {
        background-color: #f9dddd !important; border: 2px solid #d99a9a !important;
    }
    [class*="st-key-select_kind"], [class*="st-key-select_kind"] [data-testid="stVerticalBlockBorderWrapper"] {
        background-color: #dceefe !important; border: 2px solid #93bde0 !important;
    }
    [class*="st-key-select_level"], [class*="st-key-select_level"] [data-testid="stVerticalBlockBorderWrapper"] {
        background-color: #e2f2d8 !important; border: 2px solid #a8cf97 !important;
    }
    [class*="st-key-select_group"] [data-testid="stSelectbox"],
    [class*="st-key-select_kind"] [data-testid="stSelectbox"],
    [class*="st-key-select_level"] [data-testid="stSelectbox"] { background: transparent !important; }
    div[class*="st-key-exercise_"][class*="level_0"] [data-testid="stVerticalBlockBorderWrapper"] { background: #fff5e8; border-color: #e9cb99; }
    div[class*="st-key-exercise_"][class*="level_1"] [data-testid="stVerticalBlockBorderWrapper"] { background: #eaf4ff; border-color: #b7d4ee; }
    div[class*="st-key-exercise_"][class*="level_2"] [data-testid="stVerticalBlockBorderWrapper"] { background: #eef7e9; border-color: #bfdcb4; }
    div[class*="st-key-exercise_"][class*="level_3"] [data-testid="stVerticalBlockBorderWrapper"] { background: #f5ecfb; border-color: #d7c0e8; }
    [data-testid="stSidebar"] h2 { color: var(--lucky-dark); }
    [data-testid="stSidebar"] hr { border-color: #ead2ca; }
    .block-container h2, .block-container h3 { color: var(--lucky-dark); }
    .stTabs [data-baseweb="tab-highlight"] { background-color: var(--lucky-red); }
    [data-testid="stSidebar"] [data-testid="stBaseButton-primary"] {
        background: var(--lucky-red); border-color: var(--lucky-red); color: #fff;
        border-radius: 10px; font-weight: 700; min-height: 2.7rem;
    }
    [data-testid="stSidebar"] [data-testid="stBaseButton-primary"]:hover {
        background: #8f1d29; border-color: #8f1d29;
    }
    @media (max-width: 640px) {
        .block-container { padding-top: 2.7rem; }
        .algebra-hero { border-radius: 16px; }
    }
    </style>
    <header class="algebra-hero">
        <span class="algebra-eyebrow">Học toán rõ ràng · Từng bước vững vàng</span>
        <h1>Biểu thức đại số THCS</h1>
        <p>Tạo bộ bài tập hoặc luyện từng bài theo dạng và mức độ.</p>
    </header>
    """, unsafe_allow_html=True)

    with st.sidebar:
        st.header('Thiết lập bài tập')
        page = st.radio('Chế độ', ['Giáo viên', 'Học sinh', 'Thực nghiệm',
                                  'Tạo đề thử nghiệm'])
        if page == 'Thực nghiệm':
            experiment_group = st.selectbox('Nhóm thực nghiệm', list(CATALOG),
                                             index=3)
            experiment_kind = st.selectbox('Dạng bài thực nghiệm',
                                           CATALOG[experiment_group],
                                           index=(CATALOG[experiment_group].index('Cộng khác mẫu')
                                                  if experiment_group == 'Phân thức đại số' else 0))
            experiment_m = st.number_input('Giới hạn tham số thực nghiệm',
                                           min_value=3, max_value=5, value=3,
                                           help='Duyệt toàn bộ M⁴ bộ tham số ở mỗi mức.')
            sample_count = st.slider('Số bài mẫu mỗi mức', 3, 20, 8,
                                     help='Bài mẫu để xem lời giải và tự rà soát.')
            run = st.button('Chạy thực nghiệm', type='primary', width='stretch')
        elif page == 'Tạo đề thử nghiệm':
            exam_quantity = st.number_input('Số câu (10, 20 hoặc 30)', min_value=10,
                                            max_value=30, value=10, step=10)
            exam_m = st.number_input('Giới hạn tham số đề', min_value=3,
                                     max_value=8, value=5, step=1)
            fixed_seed = st.checkbox('Dùng mã đề cố định để tạo lại đề cũ', value=False)
            requested_seed = (st.number_input('Mã đề cố định', min_value=1,
                                               max_value=999999999, value=101, step=1)
                              if fixed_seed else None)
            shuffle_questions = st.checkbox('Trộn thứ tự câu trong đề', value=True,
                                            help='Giữ tỉ lệ mức độ và tập câu, chỉ đổi thứ tự theo mã đề.')
            create_exam = st.button('Tạo bộ đề', type='primary', width='stretch')
        else:
            with st.container(border=True, key='select_group'):
                group = st.selectbox('Nhóm nội dung', list(CATALOG))
            with st.container(border=True, key='select_kind'):
                kind = st.selectbox('Dạng bài', CATALOG[group])
            with st.container(border=True, key='select_level'):
                level = st.selectbox('Mức độ', levels_for(group, kind),
                                     format_func=lambda n: LEVELS[n])
        if page == 'Giáo viên':
            n = st.number_input('Số bài', min_value=1, max_value=30, value=5, step=1)
            m = st.number_input('Giới hạn tham số', min_value=2, max_value=10, value=6, step=1,
                                help='Hệ số được chọn từ 1 đến giới hạn này.')
            create = st.button('Tạo bộ bài tập', type='primary', width='stretch',
                               icon=':material/add_circle:')
        elif page == 'Học sinh':
            create = st.button('Tạo bài mới', type='primary', width='stretch',
                               icon=':material/refresh:')

    if page == 'Tạo đề thử nghiệm':
        st.subheader(f'Bộ đề thử nghiệm {exam_quantity} câu')
        st.caption('Mỗi 10 câu gồm 2 Nhận biết, 3 Thông hiểu, 3 Vận dụng, 2 Vận dụng cao. Mỗi lần bấm tạo đề sẽ có mã mới; bật mã cố định khi cần tạo lại đúng bộ câu hỏi.')
        config = (exam_quantity, exam_m, shuffle_questions, fixed_seed, requested_seed)
        if create_exam:
            with st.spinner('Đang sinh và kiểm định từng câu…'):
                try:
                    previous = st.session_state.get('exam_output')
                    for attempt in range(8):
                        exam_seed = (requested_seed if fixed_seed else
                                     random.SystemRandom().randint(1, 999999999))
                        questions = make_exam(exam_m, exam_seed, exam_quantity,
                                              shuffle_questions=shuffle_questions)
                        if (fixed_seed or previous is None or
                                [ex.question for _, _, _, ex in questions] !=
                                [ex.question for _, _, _, ex in previous[2]]):
                            break
                    else:
                        raise ValueError('Chưa tạo được bộ đề khác; hãy thử lại hoặc tăng giới hạn tham số.')
                    st.session_state['exam_output'] = (config, exam_seed, questions)
                except ValueError as error:
                    st.error(str(error))
                    return
        output = st.session_state.get('exam_output')
        if output is None or output[0] != config:
            st.info('Chọn số câu và giới hạn tham số rồi bấm **Tạo bộ đề**. Mỗi lượt bấm sẽ sinh đề mới.')
            return
        exam_seed, questions = output[1], output[2]
        st.success(f'Mã đề {exam_seed}: {len(questions)}/{exam_quantity} câu có đáp án được kiểm định bằng toán học.')
        st.caption('Đề đã loại câu trùng văn bản, tránh trùng kết quả trong cùng dạng và kiểm tra điều kiện xác định của phân thức. Mức độ và từng dòng lời giải vẫn cần thẩm định sư phạm.')
        level_counts = [sum(level == n for _, _, level, _ in questions)
                        for n in range(4)]
        distinct_kinds = len({(group, kind) for group, kind, _, _ in questions})
        groups_used = len({group for group, _, _, _ in questions})
        passed = sum(verify(ex, group) for group, _, _, ex in questions)
        e1, e2, e3, e4 = st.columns(4)
        e1.metric('Số câu', len(questions))
        e2.metric('Dạng bài khác nhau', distinct_kinds)
        e3.metric('Nhóm nội dung', groups_used)
        e4.metric('Câu qua kiểm định', f'{passed}/{len(questions)}')
        matrix = [{
            'Câu': i, 'Nhóm': group, 'Dạng': kind, 'Mức': LEVELS[level],
            'Số bước giải': len(ex.steps),
            'Số phép toán trong đề': exercise_features(group, kind, ex)['Số phép toán trong đề'],
            'Kiểm định': verify(ex, group),
        } for i, (group, kind, level, ex) in enumerate(questions, 1)]
        st.subheader('Xem trước đề bài')
        st.caption('Đây là đúng thứ tự câu trong bản đề tải về; gợi ý và đáp án nằm ở phần lời giải bên dưới.')
        for i, (group, kind, level, ex) in enumerate(questions, 1):
            with st.container(border=True):
                st.caption(f'{group} · {kind} · {LEVELS[level]}')
                st.markdown(f'**Câu {i}.** {ex.question}')
        st.subheader('Phân tích và lời giải')
        overview_tab, answer_tab, review_tab = st.tabs([
            'Ma trận và phân bố', 'Lời giải chi tiết', 'Rà soát từng câu'])
        with overview_tab:
            st.write('**Phân bố theo mức dự kiến**')
            level_table = [{
                'Mức': LEVELS[n], 'Số câu': level_counts[n],
                'Tỉ lệ (%)': round(100 * level_counts[n] / exam_quantity, 1),
            } for n in range(4)]
            st.dataframe(level_table, hide_index=True, width='stretch')
            st.bar_chart(level_table, x='Mức', y='Số câu')
            st.write('**Phân bố theo nhóm nội dung**')
            group_table = [{'Nhóm': group,
                            'Số câu': sum(g == group for g, _, _, _ in questions)}
                           for group in CATALOG]
            st.dataframe(group_table, hide_index=True, width='stretch')
            st.bar_chart(group_table, x='Nhóm', y='Số câu')
            st.write('**Ma trận đề và kiểm định**')
            st.dataframe(matrix, hide_index=True, width='stretch')
            st.caption('Ma trận cân bằng mức theo cấu hình 2–3–3–2 cho mỗi 10 câu; đây là mục tiêu thiết kế, chưa chứng minh độ khó thực tế.')
        with answer_tab:
            for i, (group, kind, _, ex) in enumerate(questions, 1):
                with st.expander(f'Câu {i} — {kind}', expanded=(i <= 2)):
                    st.markdown(f'**Câu {i}.** {ex.question}')
                    st.write('**Gợi ý:**', ex.hint)
                    for step_number, step in enumerate(ex.steps, 1):
                        explanation = ex.explanations.get(step)
                        st.caption(f'Bước {step_number}' +
                                   (f': {explanation}' if explanation else ''))
                        st.latex(step)
                    final_answer = exam_answer_latex(ex, group, kind)
                    if not ex.steps or ex.steps[-1] != final_answer:
                        st.markdown('**Kết quả và điều kiện:**' if group == 'Phân thức đại số'
                                    else '**Kết quả:**')
                        st.latex(final_answer)
        with review_tab:
            selected_question = st.selectbox('Chọn câu để rà soát',
                                              list(range(1, len(questions) + 1)),
                                              format_func=lambda number: f'Câu {number}')
            group, kind, level, ex = questions[selected_question - 1]
            features = exercise_features(group, kind, ex)
            st.markdown(ex.question)
            st.write('**Nhóm / dạng / mức dự kiến:**',
                     f'{group} · {kind} · {LEVELS[level]}')
            st.write('**Tiêu chí cấu trúc:**', features['Lý do mức dự kiến'])
            st.write('**Kỹ năng mô tả:**', features['Kỹ năng liên quan'])
            st.write('**Số phép toán trong đề:**', features['Số phép toán trong đề'])
            st.write('**Số bước giải hiển thị:**', features['Số dòng lời giải'])
            st.write('**Kiểm định đáp án và điều kiện:**',
                     'Đạt' if verify(ex, group) else 'Chưa đạt')
            st.caption('Các đặc trưng này hỗ trợ giáo viên đối chiếu. Chúng không tự xác nhận mức độ khó hoặc tính đúng của từng dòng lời giải.')
        st.download_button('Tải đề để in (HTML)',
                           exam_html(questions, exam_seed, exam_m),
                           file_name=f'de_{exam_seed}_{exam_quantity}_cau.html',
                           mime='text/html')
        st.download_button('Tải lời giải để in (HTML)',
                           exam_html(questions, exam_seed, exam_m, solutions=True),
                           file_name=f'loi_giai_{exam_seed}_{exam_quantity}_cau.html',
                           mime='text/html')
        report_rows = [
            {'Câu': i, 'Nhóm': group, 'Dạng': kind,
             'Mức dự kiến': LEVELS[level], 'Đề bài': ex.question,
             'Đáp án': str(ex.result),
             'Điều kiện loại trừ': ', '.join(map(str, ex.forbidden)),
             **exercise_features(group, kind, ex),
             'Kiểm định đáp án và điều kiện': verify(ex, group),
             'Gợi ý': ex.hint, 'Lời giải LaTeX': ' | '.join(ex.steps),
             'Mức tự đánh giá': '', 'Nhận xét': ''}
            for i, (group, kind, level, ex) in enumerate(questions, 1)
        ]
        st.download_button('Tải phiếu đối chiếu mức độ (CSV)',
                           csv_bytes(report_rows),
                           file_name=f'phieu_doi_chieu_{exam_seed}_{exam_quantity}_cau.csv',
                           mime='text/csv')
        return

    if page == 'Thực nghiệm':
        st.subheader(f'Thực nghiệm: {experiment_kind}')
        st.info('**Nút Chạy thực nghiệm dùng để kiểm chứng bộ sinh bài**, không phải cho học sinh làm bài. App duyệt các bộ tham số, kiểm tra đáp án và điều kiện xác định, đo số đề khác nhau, rồi so sánh sinh tuần tự với quay lui trên cùng miền.')
        st.markdown('**Cách dùng:** 1. Chọn nhóm và dạng bài. 2. Chọn M (mỗi tham số a, b, c, d nhận giá trị từ 1 đến M). 3. Bấm **Chạy thực nghiệm**. 4. Đọc ba tab kết quả và tải CSV để đối chiếu trong luận văn.')
        st.caption('Ví dụ mặc định Cộng khác mẫu cho thấy ràng buộc hai mẫu khác nhau có thể được cắt nhánh trước khi dựng bài. Kết quả chỉ kiểm chứng các cấu hình đã chạy; không đo hiệu quả học tập của học sinh.')
        if len(levels_for(experiment_group, experiment_kind)) == 1:
            st.info('Dạng này hiện chỉ có một mức thiết kế. Bảng kết quả giúp kiểm tra tính đúng và đa dạng; chưa chứng minh được khả năng phân hóa trong cùng dạng.')
        if run:
            with st.spinner('Đang kiểm tra các bài được sinh…'):
                st.session_state['value_experiment'] = (
                    (experiment_group, experiment_kind, experiment_m, sample_count),
                    *run_experiment(experiment_group, experiment_kind, experiment_m,
                                    sample_count=sample_count))
        output = st.session_state.get('value_experiment')
        if output is None or output[0] != (experiment_group, experiment_kind, experiment_m, sample_count):
            st.info(f'Với M={experiment_m}, mỗi mức có {experiment_m**4} bộ tham số ban đầu. Bấm **Chạy thực nghiệm** để xem bao nhiêu bộ tạo bài hợp lệ, bao nhiêu đề khác nhau và hai thuật toán có cùng đầu ra hay không.')
            return
        _, summary, review = output
        file_id = (f"{list(CATALOG).index(experiment_group) + 1}_"
                   f"{CATALOG[experiment_group].index(experiment_kind) + 1}")
        total_valid = sum(row['Bài qua kiểm định'] for row in summary)
        total_failed = sum(row['Bài không qua kiểm định'] for row in summary)
        total_unique = sum(row['Đề khác nhau'] for row in summary)
        total_pruned = sum(row['Bỏ qua nhờ cắt nhánh'] for row in summary)
        c1, c2, c3, c4 = st.columns(4)
        c1.metric('Bài hợp lệ', total_valid)
        c2.metric('Đề khác nhau', total_unique)
        c3.metric('Bài bị loại sau kiểm định', total_failed)
        c4.metric('Bộ tham số cắt nhánh', total_pruned)
        total_space = sum(row['Không gian tham số'] for row in summary)
        total_seq = sum(row['Tuần tự đã xét'] for row in summary)
        total_back = sum(row['Quay lui đã xét'] for row in summary)
        st.markdown(f'**Đọc kết quả:** Có {total_space} bộ tham số ban đầu trên {len(summary)} mức. Sinh tuần tự xét {total_seq} bộ; quay lui chỉ xét {total_back} bộ và bỏ qua sớm {total_pruned} bộ. Trong số bài đã dựng, {total_valid} bài qua kiểm định và tạo ra {total_unique} đề khác nhau.')
        equivalent = all(row['Cùng tập đề'] and row['Cùng tập kết quả'] for row in summary)
        if equivalent:
            st.success('Sinh tuần tự và quay lui cho cùng tập đề và tập kết quả ở các mức đã xét.')
            st.caption('Ý nghĩa: trong cấu hình này, cắt nhánh giảm số bộ cần dựng mà không làm mất đề hợp lệ. Nếu số cắt nhánh bằng 0, dạng bài này chưa cho thấy lợi ích cắt nhánh.')
        else:
            st.error('Hai thuật toán cho đầu ra khác nhau ở ít nhất một mức; cần rà lại ràng buộc.')
        st.caption('Đây là kiểm tra trên miền tham số hữu hạn. Thời gian là số đo của lần chạy này; nhãn mức độ là mức dự kiến theo cấu trúc, chưa phải độ khó đã được thẩm định với học sinh.')

        overview_tab, algorithm_tab, sample_tab = st.tabs([
            'Độ đa dạng theo mức', 'Đối chiếu thuật toán', 'Bài mẫu và lời giải'])
        with overview_tab:
            diversity = [{
                'Mức dự kiến': row['Mức dự kiến'],
                'Đề khác nhau': row['Đề khác nhau'],
                'Kết quả khác nhau': row['Kết quả toán học khác nhau'],
                'Tỉ lệ đề khác nhau (%)': row['Tỉ lệ đề khác nhau (%)'],
                'Tiêu chí thiết kế': row['Tiêu chí thiết kế'],
            } for row in summary]
            st.dataframe(diversity, hide_index=True, width='stretch')
            st.markdown('**Biểu đồ độ đa dạng theo mức**')
            st.bar_chart(diversity, x='Mức dự kiến',
                         y=['Đề khác nhau', 'Kết quả khác nhau'],
                         stack=False, x_label='Mức dự kiến', y_label='Số lượng')
            st.caption('Đề khác nhau tính theo văn bản; kết quả khác nhau tính theo đáp án và, với phân thức, cả điều kiện xác định. Hai số này không đo trực tiếp mức độ khó.')
            if experiment_group == 'Phân thức đại số' and experiment_kind.startswith('Điều kiện xác định'):
                st.info('Đổi tử số có thể tạo đề mới nhưng không đổi điều kiện xác định. Hãy xem cả cột kết quả khác nhau.')
        with algorithm_tab:
            comparison = [{
                'Mức': row['Mức dự kiến'],
                'Không gian tham số': row['Không gian tham số'],
                'Tuần tự đã xét': row['Tuần tự đã xét'],
                'Quay lui đã xét': row['Quay lui đã xét'],
                'Bỏ qua nhờ cắt nhánh': row['Bỏ qua nhờ cắt nhánh'],
                'Cùng tập đề': row['Cùng tập đề'],
                'Cùng tập kết quả': row['Cùng tập kết quả'],
                'Tuần tự (giây)': row['Tuần tự (giây)'],
                'Quay lui (giây)': row['Quay lui (giây)'],
            } for row in summary]
            st.dataframe(comparison, hide_index=True, width='stretch')
            st.bar_chart(comparison, x='Mức',
                         y=['Tuần tự đã xét', 'Quay lui đã xét',
                            'Bỏ qua nhờ cắt nhánh'])
            st.caption('Cắt nhánh là số bộ tham số không cần dựng bài. So sánh tốc độ cần chạy lặp nhiều lần trong môi trường cố định trước khi kết luận.')
        with sample_tab:
            selected_level = st.selectbox('Xem bài mẫu ở mức',
                                          [LEVELS[level] for level in levels_for(experiment_group, experiment_kind)])
            examples = [row for row in review if row['Mức dự kiến'] == selected_level]
            st.caption(f'{len(examples)} bài mẫu ở mức {selected_level}; chọn từng bài để xem gợi ý, lời giải và đặc trưng cấu trúc.')
            for item in examples:
                with st.expander(f"{item['Mã bài']} · {item['Dạng bài']}"):
                    st.markdown(item['Đề bài'])
                    st.write('**Gợi ý:**', item['Gợi ý'])
                    st.write('**Lời giải:**')
                    step_explanations = json.loads(item['Giải thích từng bước'])
                    for number, step in enumerate(item['Lời giải LaTeX'].split(' | '), 1):
                        explanation = step_explanations[number - 1]
                        st.caption(f'Bước {number}' +
                                   (f': {explanation}' if explanation else ''))
                        st.latex(step)
                    st.write('**Tiêu chí thiết kế:**', item['Tiêu chí thiết kế'])
                    st.write('**Đặc trưng:**',
                             f"{item['Số phép toán trong đề']} phép toán; "
                             f"{item['Số kỹ năng mô tả']} kỹ năng mô tả; "
                             f"{item['Số giá trị loại trừ']} giá trị loại trừ.")
                    st.caption('Đáp án và miền xác định đã được kiểm định bằng SymPy; từng dòng lời giải và mức độ sư phạm cần giáo viên rà soát.')
            st.dataframe([{key: row[key] for key in (
                'Mã bài', 'Mức dự kiến', 'Số dòng lời giải',
                'Số phép toán trong đề', 'Số kỹ năng mô tả',
                'Bậc tử/mẫu lớn nhất', 'Số giá trị loại trừ')}
                for row in examples], hide_index=True, width='stretch')

        st.markdown('**Tệp tải về:** Số liệu so sánh là bảng kết quả theo mức và thuật toán; phiếu rà soát bài mẫu chứa từng đề, gợi ý, lời giải và cột để giáo viên nhận xét.')
        d1, d2 = st.columns(2)
        with d1:
            st.download_button('Tải số liệu so sánh (CSV)', csv_bytes(summary),
                               file_name=f'thuc_nghiem_dang_{file_id}_M{experiment_m}.csv',
                               mime='text/csv', width='stretch')
        with d2:
            st.download_button('Tải phiếu rà soát bài mẫu (CSV)', csv_bytes(review),
                               file_name=f'phieu_danh_gia_dang_{file_id}_M{experiment_m}.csv',
                               mime='text/csv', width='stretch')
        if len(review) < sample_count * len(summary):
            st.warning(f'Miền tham số này tạo được {len(review)} bài mẫu; một số mức không đủ {sample_count} đề khác nhau.')
        return

    st.subheader(kind)
    st.caption(f'{group} · {LEVELS[level]}')
    if group == 'Tính giá trị biểu thức' and kind == 'Thu gọn rồi tính':
        st.info({
            1: 'Thông hiểu: gộp hạng tử đồng dạng rồi thay số.',
            2: 'Vận dụng: nhân đa thức, triệt tiêu hạng tử bậc hai rồi thay số.',
            3: 'Vận dụng cao: nhận ra hiệu hai bình phương, phân phối, thu gọn rồi thay số.',
        }[level])
    if group == 'Rút gọn biểu thức' and (
            'hằng đẳng thức' in kind.lower() or kind in CATALOG[group][4:12]):
        with st.expander('Bảy hằng đẳng thức đáng nhớ', icon=':material/functions:'):
            for formula in FORMULAS:
                st.latex(formula)

    if page == 'Giáo viên':
        config = (group, kind, level, m, n)
        if create:
            with st.spinner('Đang tạo bộ bài tập…'):
                exercises, _ = generate(group, kind, level, m, n)
                st.session_state['teacher_output'] = (config, exercises)
        output = st.session_state.get('teacher_output')
        if output is None or output[0] != config:
            st.info('Chọn cấu hình ở thanh bên rồi bấm **Tạo bộ bài tập**.')
            return
        exercises = output[1]
        st.caption(f'Đã tạo {len(exercises)} bài tập')
        for i, exercise in enumerate(exercises, 1):
            show_exercise(exercise, i, group, kind, level)
        if len(exercises) < n:
            st.warning('Không đủ bài khác nhau trong giới hạn tham số hiện tại.')
        return

    config = (group, kind, level)
    output = st.session_state.get('student_output')
    if create or output is None or output[0] != config:
        pool, _ = generate(group, kind, level, 8, 1)
        output = (config, pool)
        st.session_state['student_output'] = output
    if output[1]:
        show_exercise(output[1][0], 1, group, kind, level)
    else:
        st.warning('Chưa tạo được bài cho cấu hình này. Hãy chọn dạng hoặc mức khác.')


if __name__ == '__main__':
    main()
