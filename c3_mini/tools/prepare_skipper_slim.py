"""Remove disabled services from C3's loop to leave room for TLS peak allocations."""
import ast
from pathlib import Path
import shutil

ROOT = Path(__file__).resolve().parents[1]
OLD = ROOT/'deploy/skipper-sen55-2026-11-13_06'
BASE = ROOT/'deploy/skipper-sen55-2026-11-13_07'


class LoopOnly(ast.NodeTransformer):
    disabled = {'sc_uploader','sc_enabled','sps30_service','status_srv'}

    def visit_If(self,node):
        names = {n.id for n in ast.walk(node.test) if isinstance(n,ast.Name)}
        sps = any(isinstance(n,ast.Constant) and n.value=='Sps30Sensor' for n in ast.walk(node.test))
        if names & self.disabled or any(n.startswith(('sc_','SC_')) for n in names) or sps:
            return [n for item in node.orelse for n in self.as_list(self.visit(item))]
        self.generic_visit(node)
        if not node.body: node.body=[ast.Pass()]
        return node

    def visit_Try(self,node):
        assigned={n.id for n in ast.walk(node) if isinstance(n,ast.Name) and isinstance(n.ctx,ast.Store)}
        if assigned and all(n.startswith(('sc_','SC_')) for n in assigned): return None
        return self.generic_visit(node)

    @staticmethod
    def as_list(value):
        return value if isinstance(value,list) else ([] if value is None else [value])

    def visit_Assign(self,node):
        names = {n.id for target in node.targets for n in ast.walk(target) if isinstance(n,ast.Name)}
        if names and all(n.startswith(('sc_','SC_')) or n in (
                'last_measurement_for_sc','sps30_service','status_srv','request') for n in names):
            return None
        if names=={'external_mgr'}:
            node.value=ast.Constant(None)
        return node

    def visit_Expr(self,node):
        if isinstance(node.value,ast.Call) and isinstance(node.value.func,ast.Name) and node.value.func.id in (
                'handle_status_request','publish_sps30_capture','sc_reset'):
            return None
        return node


def main():
    BASE.mkdir(exist_ok=True)
    (BASE/'.gitignore').write_text('*\n',encoding='utf-8')
    if not (BASE/'source').exists():
        shutil.copytree(OLD/'source',BASE/'source',ignore=shutil.ignore_patterns('__pycache__'))
    shutil.copyfile(OLD/'skipper.local.json',BASE/'skipper.local.json')
    path=BASE/'source/main.py'
    tree=ast.parse((OLD/'source/main.py').read_text(encoding='utf-8'))
    keep=[]
    for node in tree.body:
        if isinstance(node,ast.FunctionDef):
            if node.name in ('start_status_server','handle_status_request'): continue
            if node.name=='main': node=LoopOnly().visit(node)
        if isinstance(node,ast.ImportFrom) and node.module=='uploader.external_manager': continue
        if isinstance(node,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='FIRMWARE_VERSION' for t in node.targets):
            node.value=ast.Constant('2026-11-13_07')
        keep.append(node)
    tree.body=keep
    ast.fix_missing_locations(tree)
    path.write_text('# Skipper C3: disabled SC/SPS30/web services omitted to fit HiveMQ TLS.\n'+ast.unparse(tree)+'\n',encoding='utf-8')
    main_node=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='main')
    used={n.id for n in ast.walk(main_node) if isinstance(n,ast.Name)}
    bad={n for n in used if n.startswith(('sc_','SC_')) or n in LoopOnly.disabled}
    if bad: raise ValueError('Unremoved disabled service reference: '+str(bad))
    print('Prepared slim .07 main loop, preserving shared sampling/MQTT/OTA functions')


if __name__=='__main__':main()
