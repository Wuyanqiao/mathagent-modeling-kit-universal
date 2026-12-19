"""Localize audited, standalone algorithms in a click-to-run submission.

Only recognize ordinary static imports. Never load code from a workspace
during analysis. The original computations stay unchanged, and the exported
helper is a byte-identical copy of the public, independently runnable module.
"""
from __future__ import annotations

import ast
from functools import cached_property
import hashlib
from importlib.metadata import PackageNotFoundError,version
from pathlib import Path
import re
import sys

from . import paths
from .execution_checks import local, fingerprint

_PREFIX = "_utils.algorithms"
_PACKAGE = "numerical_methods"
_DISTRIBUTION = {"sklearn":"scikit-learn","PIL":"Pillow","cv2":"opencv-python","fitz":"PyMuPDF"}


def _tree(source, label):
    try:
        return ast.parse(source,filename=label)
    except SyntaxError as exc:
        raise ValueError(f"{label} 无法解析，第 {exc.lineno} 行。") from exc


def _top_modules(tree):
    for node in ast.walk(tree):
        if isinstance(node,ast.Import):
            for alias in node.names:
                yield alias.name.partition(".")[0]
        elif isinstance(node,ast.ImportFrom):
            if node.level:
                raise ValueError("独立算法文件中不能相对导入组件。")
            yield node.module.partition(".")[0]


class SolverBundle:
    """One export only. Record exactly which checked inputs it depends on."""

    def __init__(self, ws: Path, stage: Path, origins: dict, names: list[str]):
        self.ws, self.stage, self.origins = ws, stage, origins
        self.reserved = any(any(p.lower() in (_PACKAGE,_PACKAGE+".py") for p in Path(n).parts)
                            for n in names)
        self.included = set()
        self.packages = set()
        self.dest = stage / "code" / _PACKAGE

    def _checked(self, leaf):
        source = local(paths.VENDOR_ALGORITHMS_DIR.resolve(),leaf)
        rel = "_utils/algorithms/"+leaf
        candidate = local(self.ws,rel)
        if not (candidate.is_file() and source.is_file()):
            raise ValueError(f"缺少 {rel}，请先检查工作区辅助文件。")
        content = source.read_bytes()
        digest = hashlib.sha256(content).hexdigest()
        if not content or fingerprint(candidate) != digest:
            raise ValueError(f"{rel} 与发行源码不同。请保留原件，将改写算法独立整理到 code/ 再导出。")
        self.origins[rel] = digest
        return content

    @cached_property
    def catalog(self):
        from .laboratory import FUNCTIONS
        if self.reserved:
            raise ValueError(f"交付脚本名与保留目录 {_PACKAGE} 冲突。")
        init = "_utils/__init__.py"
        marker = local(self.ws,init)
        if marker.exists():
            if _tree(marker.read_bytes(),init).body:
                raise ValueError("工作区初始化含其他逻辑，不能静默跳过。")
            if marker.stat().st_size:
                self.origins[init] = fingerprint(marker)
        package = _tree(self._checked("__init__.py"),_PREFIX)
        declared = next((node.value for node in package.body if isinstance(node,ast.AnnAssign)
                         and isinstance(node.target,ast.Name) and node.target.id=="ALGORITHM_CATALOG"),None)
        if declared is None:
            raise ValueError("未找到公开算法清单。")
        classic = [r["id"] for r in ast.literal_eval(declared)]
        refs = dict.fromkeys([*classic,*FUNCTIONS])
        top = {fn:mod for mod,fn in (k.split(".") for k in classic)}
        return {k.split(".")[0] for k in refs},top

    def _add(self, module):
        if module in self.included:
            return
        if not module.isidentifier() or module not in self.catalog[0]:
            raise ValueError(f"无法确认独立算法 {module}。请使用已登记模块的静态导入。")
        data = self._checked(module+".py")
        libs = set(_top_modules(_tree(data,module)))
        if libs & {"_utils","mathagent_kit","plot_utils",_PACKAGE}:
            raise ValueError(f"{module} 仍依赖套件内部逻辑。")
        self.packages.update(_DISTRIBUTION.get(n,n) for n in libs if n not in sys.stdlib_module_names)
        if not self.included:
            self.dest.mkdir(parents=True)
            (self.dest/"__init__.py").write_text('"""Local numerical methods. See LICENSE.txt."""\n',encoding="utf8")
            notice = local(paths.KIT_ROOT.resolve(),"LICENSE")
            if not notice.is_file() or not notice.stat().st_size:
                raise ValueError("未找到随算法附带的许可声明，不能导出副本。")
            (self.dest/"LICENSE.txt").write_bytes(notice.read_bytes())
        (self.dest/(module+".py")).write_bytes(data)
        self.included.add(module)

    def _statement(self,node):
        if isinstance(node,ast.ImportFrom):
            name = node.module or ""
            if node.level or not (name == _PREFIX or name.startswith(_PREFIX+".")):
                return None
            if any(n.name=="*" for n in node.names):
                raise ValueError("请逐个导入实际使用的算法，不能使用通配导入。")
            if name != _PREFIX:
                module = name[len(_PREFIX)+1:]
                self._add(module)
                node.module = _PACKAGE+"."+module
                return ast.unparse(node)
            statements = []
            modules,top = self.catalog
            for item in node.names:
                if item.name in modules:
                    self._add(item.name)
                    parent = _PACKAGE
                elif item.name in top:
                    self._add(top[item.name])
                    parent = _PACKAGE+"."+top[item.name]
                else:
                    raise ValueError("请导入具体求解函数或模块，不能依赖运行期算法注册表。")
                statements.append(ast.unparse(ast.ImportFrom(module=parent,names=[item],level=0)))
            return "; ".join(statements)
        if isinstance(node,ast.Import):
            updated = False
            for item in node.names:
                if item.name.startswith(_PREFIX+"."):
                    if not item.asname:
                        raise ValueError("请使用 import ... as 别名，或从具体算法模块导入函数。")
                    module = item.name[len(_PREFIX)+1:]
                    self._add(module)
                    item.name = _PACKAGE+"."+module
                    updated = True
            if updated:
                return ast.unparse(node)
        return None

    def adapt(self,source,name):
        if "_utils" not in source:
            return source
        raw = source.encode()
        tree = _tree(source,name)
        offsets = [0]
        for line in raw.splitlines(keepends=True):
            offsets.append(offsets[-1]+len(line))
        edits = []
        for node in ast.walk(tree):
            if isinstance(node,ast.Constant) and isinstance(node.value,str) and re.search(r"\b_utils\b",node.value):
                raise ValueError("导出不支持动态引用或拼接私有工具路径。")
            replacement = self._statement(node)
            if replacement is not None:
                edits.append((offsets[node.lineno-1]+node.col_offset,
                              offsets[node.end_lineno-1]+node.end_col_offset,replacement.encode()))
        for i,j,repl in sorted(edits,reverse=True):
            raw = raw[:i]+repl+raw[j:]
        return raw.decode()

    def requirements(self,declared):
        """Only inspect distributions; never install packages during export."""
        def norm(s):
            return re.sub(r"[-_.]+","-",re.split(r"[=~>]",s)[0].lower())
        out = list(declared)
        present = {norm(s) for s in out}
        for item in sorted(self.packages):
            if norm(item) in present:
                continue
            try:
                v = version(item)
            except PackageNotFoundError:
                out.append(item)
            else:
                out.append(item+"=="+v)
        return out
