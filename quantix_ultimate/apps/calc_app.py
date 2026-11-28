"""CALC window: a basic calculator. Expressions are evaluated safely (no eval)."""

import ast
import operator

import config
import ui_kit as K
from ui_kit import Widget
from windows import App

_OPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
        ast.Div: operator.truediv, ast.Mod: operator.mod}


def safe_eval(expr):
    """Evaluates + - * / % and unary minus on numbers only."""
    expr = expr.replace("×", "*").replace("÷", "/")
    tree = ast.parse(expr, mode="eval")

    def ev(node):
        if isinstance(node, ast.Expression):
            return ev(node.body)
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
            return node.value
        if isinstance(node, ast.BinOp) and type(node.op) in _OPS:
            return _OPS[type(node.op)](ev(node.left), ev(node.right))
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.USub, ast.UAdd)):
            v = ev(node.operand)
            return -v if isinstance(node.op, ast.USub) else v
        raise ValueError("unsupported")

    return ev(tree)


def fmt(v):
    if isinstance(v, float):
        if v.is_integer() and abs(v) < 1e15:
            return str(int(v))
        return f"{v:.10g}"
    return str(v)


KEYS = [["C", "DEL", "%", "÷"],
        ["7", "8", "9", "×"],
        ["4", "5", "6", "-"],
        ["1", "2", "3", "+"],
        ["+/-", "0", ".", "="]]
OPS = set("%÷×-+")


class CalcApp(App):
    wid = "calc"
    title = "CALCULATOR"
    icon = "calc"
    size = (256, 316)

    def layout(self):
        s = self.s
        cw, ch = self.content_size
        g = int(6 * s)
        self.display = (0, 0, cw, int(58 * s))
        top = self.display[3] + g
        kw = (cw - 3 * g) // 4
        kh = (ch - top - 4 * g) // 5
        self.widgets = []
        for r, row in enumerate(KEYS):
            for c, k in enumerate(row):
                self.widgets.append(Widget(f"k{r}{c}", (c * (kw + g), top + r * (kh + g), kw, kh),
                                           k, "key", dwell=config.KEY_DWELL_TIME,
                                           font=13 if len(k) > 1 else 18))
        self.keymap = {f"k{r}{c}": k for r, row in enumerate(KEYS) for c, k in enumerate(row)}
        self.expr = ""
        self.result = None
        self.history = ""

    def press(self, k):
        """Pure logic, also used by the self test."""
        if k == "C":
            self.expr, self.result, self.history = "", None, ""
        elif k == "DEL":
            self.expr = self.expr[:-1]
            self.result = None
        elif k == "=":
            if not self.expr:
                return
            try:
                v = safe_eval(self.expr)
                self.history = self.expr + " ="
                self.result = fmt(v)
                self.expr = self.result
            except ZeroDivisionError:
                self.result, self.history, self.expr = "ERROR", self.expr + " =", ""
            except (ValueError, SyntaxError, TypeError):
                self.result, self.history, self.expr = "ERROR", self.expr + " =", ""
        elif k == "+/-":
            if self.expr.startswith("-(") and self.expr.endswith(")"):
                self.expr = self.expr[2:-1]
            elif self.expr:
                self.expr = f"-({self.expr})"
        else:
            if self.result == "ERROR":
                self.result = None
            if k in OPS and (not self.expr or self.expr[-1] in OPS):
                if k == "-" and (not self.expr or self.expr[-1] != "-"):
                    self.expr += k
                elif self.expr:
                    self.expr = self.expr[:-1] + k
                return
            if len(self.expr) < 32:
                self.expr += k

    def on_activate(self, widget_id, ctx):
        self.press(self.keymap[widget_id])
        ctx.sound.play("key")

    def draw(self, frame, glow, ox, oy, ctx, view):
        s, T = self.s, ctx.T
        x, y, w, h = self.display
        rect = (ox + x, oy + y, w, h)
        K.rounded_rect(frame, rect, int(8 * s), (18, 11, 6), -1)
        K.rounded_rect(frame, rect, int(8 * s), K.CYAN_SOFT, 1)
        T(frame, self.history, (ox + x + w - int(10 * s), oy + y + int(14 * s)), 10, K.GREY, "rm")
        main = self.expr or (self.result or "0")
        if self.result == "ERROR" and not self.expr:
            main = "ERROR"
        size = 24
        while size > 12 and T.size(main, size, bold=True)[0] > w - int(20 * s):
            size -= 2
        T(frame, main, (ox + x + w - int(10 * s), oy + y + h - int(18 * s)), size,
          K.RED if main == "ERROR" else K.WHITE, "rm", bold=True)
        self.draw_widgets(frame, glow, ox, oy, ctx, view)
