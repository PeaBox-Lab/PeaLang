import argparse,base64,sys,json

from pathlib import Path

from .runtime import execute,Interpreter,PeaError

from .tooling import format_file,check_source,discover_pea,generate_docs

from .project import load_manifest,init_project,add_dependency,remove_dependency,project_info

from . import __version__
from .package_manager import load_pea_toml

def _print_error(e):
    frames = getattr(e, "frames", None)
    if frames:
        print(f"Error: {e}", file=sys.stderr)
        print("Traceback (most recent call last):", file=sys.stderr)
        for frame in frames:
            src = frame.get("source", "<input>")
            line = frame.get("line", 0)
            name = frame.get("name", "<anonymous>")
            print(f"  File \"{src}\", line {line}, in {name}", file=sys.stderr)
    else:
        print(f"Error: {e}", file=sys.stderr)


_REPL_HELP = '''PeaLang REPL
  help, ?, :help          show this help
  help <topic>            show a language topic (for example: help variables)
  :vars                   list variables in this session
  :clear                  reset this session
  exit, quit              leave the REPL

Try it
  print 1 + 2
  let x = 5
  x * 2
  help cli

From the shell
  pea run FILE.pea        run a program
  pea quickstart          first-run guide
  pea help <topic>        the same language topics
'''


def _repl_meta(line):
    """Return (action, topic) for REPL-only commands, otherwise None.

    Calls with parentheses, such as help() and help("match"), stay in the
    language so the builtin help function still works as documented.
    """
    text=line.strip()
    if not text or '(' in text:return None
    if text in ('help',':help','?',':?'):return 'help',None
    if text.startswith(':help '):
        topic=text[len(':help '):].strip().strip('"\'')
        return ('topic',topic) if topic else ('help',None)
    if text.startswith('help '):
        topic=text[len('help '):].strip().strip('"\'')
        return ('topic',topic) if topic else ('help',None)
    if text.startswith('?'):
        topic=text[1:].strip().strip('"\'')
        return ('topic',topic) if topic else ('help',None)
    if text==':vars':return 'vars',None
    if text==':clear':return 'clear',None
    return None


def _repl_help_text():
    """Return the concise REPL help shown by help, ?, and :help."""
    return _REPL_HELP


def _repl_run_source(source,vm):
    from .ast_nodes import ExprStmt
    from .runtime import compile_source
    try:
        program=compile_source(source,'<repl>')
        echo=bool(program.statements) and isinstance(program.statements[-1],ExprStmt)
        result=vm.run(program,'<repl>')
        if echo and result is not None:print(vm.stringify(result))
    except PeaError as e:_print_error(e)


def repl():

    print(f'PeaLang {__version__} interactive REPL - type help or ? for commands, exit to quit')
    vm=Interpreter();buf=''

    while True:

        try:line=input('... ' if buf else 'pea> ')

        except (EOFError,KeyboardInterrupt):print();break

        if buf:

            buf+=line+'\n'

            if buf.count('{')>buf.count('}'):continue

            _repl_run_source(buf,vm);buf='';continue

        if line.strip() in ('exit','quit'):break

        meta=_repl_meta(line)

        if meta:

            action,topic=meta

            if action=='help':print(_REPL_HELP)

            elif action=='topic':

                from .help import help as pea_help

                print(pea_help(topic))

            elif action=='vars':

                names=sorted(k for k in vm.global_env.values if not k.startswith('_'))

                print(', '.join(names) if names else '(none)')

            elif action=='clear':vm=Interpreter();print('State cleared.')

            continue

        buf=line+'\n'

        if buf.count('{')>buf.count('}'):continue

        _repl_run_source(buf,vm);buf=''

def run_file(path,allow_process=False):

    p=Path(path).resolve();mf,data=load_manifest(p)

    kwargs={}

    if mf:kwargs={'project_root':mf.parent,'dependencies':data.get('dependencies',{})}

    try:execute(p.read_text(encoding='utf-8'),source_name=str(p),base_dir=p.parent,allow_process=allow_process,**kwargs)

    except (PeaError,OSError) as e:_print_error(e);return 1

    return 0

def main(argv=None):

    argv=list(sys.argv[1:] if argv is None else argv)

    if not argv:return repl()

    if argv[0] in ('--version','-V'):print(f'PeaLang {__version__}');return 0

    if argv[0] in ('--help','-h'):
        print(f'PeaLang {__version__}')
        print('usage: pea <command> [args]')
        print('start: pea help | pea info | pea doctor | pea run FILE | pea eval -e CODE')
        print('roadmap: docs/ONE_LANGUAGE_ROADMAP.md')
        return 0

    c=argv[0]

    try:

        if c=='stdlib':

            from .stdlib import stdlib_manifest

            print(json.dumps(stdlib_manifest(),indent=2));return 0

        if c=='spec':

            from .specification import verify_spec

            report=verify_spec();print(json.dumps(report,indent=2));return 0 if report['ok'] else 1

        if c=='features':

            from .compatibility import FEATURES

            for name,f in sorted(FEATURES.items()):print(f'{name}: {f.stability.value} (since {f.since})')

            return 0

        if c=='keygen-ed25519':

            from .ed25519_signing import generate_ed25519_keypair

            private=argv[1] if len(argv)>1 else 'pea-ed25519.key';public=argv[2] if len(argv)>2 else private+'.pub';kid,_,_=generate_ed25519_keypair(private,public);print(kid);return 0

        if c=='sign-ed25519':

            from .ed25519_signing import sign_ed25519

            p,_=sign_ed25519(argv[1],argv[2]);print(p);return 0

        if c=='verify-ed25519':

            from .ed25519_signing import verify_ed25519

            verify_ed25519(argv[1],argv[2],argv[3]);print('Ed25519 signature: valid');return 0

        if c=='keygen':

            from .signing import generate_key

            path=argv[1] if len(argv)>1 else 'pea-signing.key';print(generate_key(path));return 0

        if c=='sign':

            from .signing import sign_package

            p,_=sign_package(argv[1],argv[2]);print(p);return 0

        if c=='verify':

            from .signing import verify_package

            verify_package(argv[1],argv[2],argv[3]);print('Signature: valid');return 0

        if c=='trust':

            from .signing import TrustStore

            store=TrustStore(argv[1]);kid=store.trust_key(argv[2],argv[3] if len(argv)>3 else None);print(kid);return 0

        if c=='profile':

            from .compiler import compile_source_to_bytecode

            from .vm import VirtualMachine

            from .observability import Profiler,Coverage,Instrumentation

            path=Path(argv[1]);prof=Profiler().start();cov=Coverage();vm=VirtualMachine(instrumentation=Instrumentation(prof,cov));vm.run(compile_source_to_bytecode(path.read_text(encoding='utf-8'),str(path)));prof.stop();print(json.dumps({'profile':prof.report(),'coverage':cov.report()},indent=2));return 0

        if c=='benchmark':

            from .benchmark import benchmark_source
            import json as _json
            from pathlib import Path as _Path

            path=_Path(argv[1]);iterations=20;baseline_path=None;save_baseline_path=None
            i=2
            while i+1<len(argv):
                if argv[i]=='--iterations':iterations=int(argv[i+1]);i+=2;continue
                if argv[i]=='--baseline':baseline_path=argv[i+1];i+=2;continue
                if argv[i]=='--save-baseline':save_baseline_path=argv[i+1];i+=2;continue
                break

            if not path.exists():
                print(f'benchmark source not found: {path}');return 1

            result=benchmark_source(path.read_text(encoding='utf-8'),iterations,str(path))

            if save_baseline_path is not None:
                with open(str(save_baseline_path),'w',encoding='utf-8') as bf:_json.dump(result,bf,indent=2)
                print(f'saved baseline to {save_baseline_path}');return 0

            if baseline_path is not None and _Path(baseline_path).exists():
                with open(str(baseline_path),encoding='utf-8') as bf:baseline=_json.load(bf)
                baseline_median=float(baseline.get('median_ms') or baseline.get('mean_ms') or 0)
                current_median=float(result.get('median_ms') or result.get('mean_ms') or 0)
                regression_pct=0.0 if baseline_median==0 else ((current_median-baseline_median)/baseline_median)*100
                ok=regression_pct<=10.0
                print(_json.dumps({'baseline_median_ms':baseline_median,'current_median_ms':current_median,'regression_pct':regression_pct,'threshold_pct':10.0,'ok':ok},indent=2))
                return 0 if ok else 1

            print(json.dumps(result,indent=2));return 0

        if c=='serve':

            from .runtime_http import serve

            host='127.0.0.1';port=8787

            for x in argv[1:]:

                if x.startswith('--host='):host=x.split('=',1)[1]

                if x.startswith('--port='):port=int(x.split('=',1)[1])

            print(f'PeaLang runtime service on http://{host}:{port}');return serve(host,port)

        if c=='sdk':

            from .host_bindings import HOST_SDK_NAMES, build_host_sdk_namespace

            sub=argv[1] if len(argv)>1 else None

            if sub=='list':

                print("Available host SDKs: "+", ".join(sorted(HOST_SDK_NAMES.keys())))

                return 0

            if sub=='generate':

                lang=argv[2] if len(argv)>2 else None

                target=argv[3] if len(argv)>3 else f"{lang}-sdk"

                if lang not in HOST_SDK_NAMES:

                    print(f"Unknown SDK language: {lang} (available: {', '.join(sorted(HOST_SDK_NAMES.keys()))})")

                    return 1

                out=HOST_SDK_NAMES[lang](target)

                print(f"Generated {lang} SDK at {out['root']}:")

                for f in out['files']:

                    print(f"  {f}")

                return 0

            print(f"Usage: pea sdk list|generate <lang> <dir>|codegen <source.pea> <lang> <dir>\nAvailable SDKs: {', '.join(sorted(HOST_SDK_NAMES.keys()))}")

            return 1

        if c=='sdk-codegen':

            from .host_bindings import generate_sdk_from_source

            source_path=argv[1] if len(argv)>1 else None

            lang=argv[2] if len(argv)>2 else None

            target=argv[3] if len(argv)>3 else f"{lang}-sdk"

            if not source_path or not lang:

                print("Usage: pea sdk-codegen <source.pea> <lang> <dir>")

                return 1

            src_path=Path(source_path)

            if not src_path.exists():

                print(f"source not found: {src_path}")

                return 1

            source=src_path.read_text(encoding="utf-8")

            out=generate_sdk_from_source(source, lang, target)

            if "error" in out:

                print(out["error"])

                return 1

            print(f"Generated {lang} SDK from {src_path} at {out['root']}:")

            for f in out['files']:

                print(f"  {f}")

            return 0

        if c=='pkg-init':

            from .package_manager import init_manifest

            print(init_manifest(argv[1] if len(argv)>1 else '.'));return 0

        if c in ('lock','install','uninstall','audit','quality','build','deps','update','outdated','clean'):

            from .package_manager import write_lock,install,uninstall,audit,build_package,install_remote,install_remote_verified,quality_check,check_lock,lock_drift,refresh_lock,list_dependencies,outdated,dependency_tree,dependency_graph,clean,DEFAULT_REGISTRY

            # Find root: first non-flag argument after argv[0]
            rootnext=[a for a in argv[1:] if not a.startswith('-')]
            root=rootnext[0] if rootnext else '.'

            if c=='lock':
                args=argv[1:]
                def _option(flag,default=None):
                    for i,a in enumerate(args):
                        if a==flag and i+1<len(args):return args[i+1]
                    return default
                root_candidates=[]
                i=0
                while i<len(args):
                    if args[i] in ('--registry','--token'):i+=2;continue
                    if not args[i].startswith('-'):root_candidates.append(args[i])
                    i+=1
                root=root_candidates[0] if root_candidates else '.'
                offline='--offline' in args
                if '--update' in args:
                    result=refresh_lock(root,registry_resolve='--registry-resolve' in args,offline=offline,registry=_option('--registry'),token=_option('--token'))
                    print(json.dumps(result,indent=2));return 0
                if '--check' in argv:
                    result=lock_drift(root,offline=offline,registry=_option('--registry'),token=_option('--token'))
                    print(json.dumps(result,indent=2));return 0 if result['ok'] else 1
                p,_=write_lock(root,registry_resolve='--registry-resolve' in args,offline=offline,registry=_option('--registry'),token=_option('--token'));print(p);return 0

            if c=='deps':
                if '--security' in argv[1:]:
                    from .dependency_security import scan_dependencies
                    args=argv[1:]
                    def _opt(flag,default=None):
                        for i,a in enumerate(args):
                            if a==flag and i+1<len(args):return args[i+1]
                        return default
                    skip=set()
                    for flag in ('--advisories','--policy'):
                        for i,a in enumerate(args):
                            if a==flag and i+1<len(args):skip.add(i+1)
                    positional=[a for i,a in enumerate(args) if not a.startswith('-') and i not in skip]
                    scan_root=positional[0] if positional else '.'
                    report=scan_dependencies(
                        scan_root,
                        advisory_path=_opt('--advisories'),
                        policy_path=_opt('--policy'),
                    )
                    print(json.dumps(report,indent=2))
                    return 0 if report['ok'] else 1
                if '--tree' in argv[1:]:
                    report=dependency_graph(root)
                    if '--json' in argv[1:]:
                        print(json.dumps(report,indent=2));return 0 if report['ok'] else 1
                    print(json.dumps(report['tree'],indent=2))
                    for cycle in report['cycles']:
                        print('Warning: dependency cycle: '+' -> '.join(cycle['cycle']),file=sys.stderr)
                    for conflict in report['conflicts']:
                        print(f"Warning: conflicting versions for {conflict['name']}: {', '.join(conflict['versions'])}",file=sys.stderr)
                    return 0
                print(json.dumps(list_dependencies(root),indent=2));return 0

            if c=='install':
                args=argv[1:]
                name=None;version=None;registry=DEFAULT_REGISTRY;token=None;public_key=None;key_id=None;trust_store=None;verify=False;offline=False;cache_dir=None
                i=0
                while i<len(args):
                    if args[i] in ('--registry','--token','--public-key','--key-id','--trust-store','--cache-dir') and i+1<len(args):
                        flag=args[i];value=args[i+1]
                        if flag=='--registry':registry=value
                        elif flag=='--token':token=value
                        elif flag=='--public-key':public_key=value
                        elif flag=='--key-id':key_id=value
                        elif flag=='--cache-dir':cache_dir=value
                        else:trust_store=value
                        i+=2;continue
                    if args[i]=='--verify':verify=True;i+=1;continue
                    if args[i]=='--offline':offline=True;i+=1;continue
                    if name is None:name=args[i]
                    elif version is None:version=args[i]
                    i+=1
                if not name:
                    print('Usage: pea install <name> [@version] [--verify] [--offline] [--registry URL] [--token TOKEN] [--public-key PATH] [--key-id ID] [--trust-store PATH] [--cache-dir DIR]');return 1
                if verify:
                    result=install_remote_verified(name,version,registry,token,public_key=public_key,key_id=key_id,trust_store=trust_store,offline=offline,cache_dir=cache_dir)
                    print(json.dumps(result,indent=2));return 0
                install_remote(name,version,registry,token)
                print(f'Installed: {name}')
                return 0

            if c=='uninstall':
                name=argv[1] if len(argv)>1 else None
                proj=argv[2] if len(argv)>2 else '.'
                if not name:
                    print('Usage: pea uninstall <name> [path]');return 1
                result=uninstall(name, proj)
                print(json.dumps(result,indent=2))
                return 0 if result['removed'] else 1

            if c=='quality':
                from .package_manager import quality_check
                root=argv[1] if len(argv)>1 else '.'
                result=quality_check(root)
                print(json.dumps(result,indent=2))
                return 0 if result['ok'] else 1

            if c=='audit':
                # Package audit for pea.toml projects; repo closure audit otherwise.
                if '--write-interface-doc' in argv[1:] or not (Path(root)/'pea.toml').exists():
                    p=argparse.ArgumentParser(prog='pea audit')
                    p.add_argument('path',nargs='?',default='.')
                    p.add_argument('--json',action='store_true')
                    p.add_argument('--write-interface-doc',action='store_true')
                    a=p.parse_args(argv[1:])
                    from .audit_closure_v0991 import audit_repository, write_interface_markdown
                    if a.write_interface_doc:
                        out=write_interface_markdown(a.path)
                        if not a.json: print(out)
                    report=audit_repository(a.path)
                    print(json.dumps(report,indent=2));return 0 if report.get('passed') else 1
                issues=audit(root)
                if issues:
                    for x in issues:print('AUDIT '+x)
                    return 1
                print('Audit: clean');return 0

            if c=='update':
                from .package_manager import update
                args=[a for a in argv[1:] if not a.startswith('-')]
                root=args[0] if args else '.'
                result=update(root)
                print(json.dumps(result,indent=2));return 0 if result['ok'] else 1

            if c=='outdated':
                from .package_manager import outdated
                root=argv[1] if len(argv)>1 and not argv[1].startswith('-') else '.'
                result=outdated(root)
                print(json.dumps(result,indent=2));return 0 if result['ok'] else 1

            if c=='clean':
                args=[a for a in argv[1:] if not a.startswith('-')]
                root=args[0] if args else '.'
                result=clean(root, '--all' in argv[1:])
                print(json.dumps(result,indent=2));return 0

            if c=='build':
                p=argparse.ArgumentParser(prog='pea build')
                p.add_argument('root',nargs='?',default='.')
                p.add_argument('-o','--output')
                p.add_argument('--library',action='store_true',help='Build a library package (.pelib)')
                a=p.parse_args(argv[1:])
                root_path=a.root
                if a.library:
                    from .package_manager import build_library
                    out,h=build_library(root_path,a.output)
                    print(f'{out}\nsha256 {h}')
                else:
                    out,h=build_package(root_path,a.output)
                    print(f'{out}\nsha256 {h}')
                return 0

        if c=='plugin':
            from .plugin_security import discover_plugins,init_plugin_manifest,load_trusted_plugin,scan_plugins,validate_plugin_manifest

            sub=argv[1] if len(argv)>1 else None
            args=argv[2:]

            def _opt(flag,default=None):
                for i,a in enumerate(args):
                    if a==flag and i+1<len(args):return args[i+1]
                return default

            def _opts(flag):
                return [args[i+1] for i,a in enumerate(args) if a==flag and i+1<len(args)]

            def _pos(value_flags=()):
                skip=set()
                for flag in value_flags:
                    for i,a in enumerate(args):
                        if a==flag and i+1<len(args):skip.add(i+1)
                return [a for i,a in enumerate(args) if not a.startswith('-') and i not in skip]

            root=_opt('--root','.')
            policy_path=_opt('--policy')
            trust_store=_opt('--trust-store')

            if sub=='init':
                positional=_pos(('--root','--policy','--trust-store','--version','--description','--signature','--key-id','--capability','--function','--type','--operator','--namespace','--trusted-key'))
                if len(positional)<2:
                    print('Usage: pea plugin init <name> <module.py> [--root DIR] [--version VER] [--capability NAME] [--function NAME] [--type NAME] [--operator SYMBOL] [--namespace NAME] [--signature FILE] [--key-id ID] [--trusted-key ID] [--require-signature] [--policy FILE]');return 1
                result=init_plugin_manifest(
                    root,positional[0],positional[1],_opt('--version','0.1.0'),
                    description=_opt('--description',''),
                    capabilities=_opts('--capability'),functions=_opts('--function'),
                    types=_opts('--type'),operators=_opts('--operator'),
                    namespaces=_opts('--namespace'),signature=_opt('--signature'),
                    key_id=_opt('--key-id'),policy_path=policy_path,
                    require_signature='--require-signature' in args,
                    trusted_key_ids=_opts('--trusted-key'),
                )
                print(json.dumps(result,indent=2));return 0
            if sub=='list':
                from .plugin_security import PluginPolicy,load_plugin_policy
                policy=None
                if policy_path:
                    policy,_=load_plugin_policy(root,policy_path)
                report=scan_plugins(root,policy=policy,policy_path=policy_path,trust_store=trust_store)
                print(json.dumps(report,indent=2));return 0 if report['ok'] else 1
            if sub=='verify':
                positional=_pos(('--root','--policy','--trust-store'))
                if not positional:
                    print('Usage: pea plugin verify <manifest.json> [--root DIR] [--policy FILE] [--trust-store PATH]');return 1
                report=validate_plugin_manifest(positional[0],root,policy_path=policy_path,trust_store=trust_store)
                sys.stdout.write(json.dumps(report,indent=2))
                return 0 if report['ok'] else 1
            if sub=='load':
                positional=_pos(('--root','--policy','--trust-store'))
                if not positional:
                    print('Usage: pea plugin load <manifest.json> [--root DIR] [--policy FILE] [--trust-store PATH]');return 1
                report=load_trusted_plugin(positional[0],root,policy_path=policy_path,trust_store=trust_store)
                sys.stdout.write(json.dumps(report,indent=2))
                return 0
            print('Usage: pea plugin init|list|verify|load ...');return 1

        if c=='cache':
            from .offline_cache import cache_package,find_cached,list_cached,remove_cached,export_cache,import_cache
            sub=argv[1] if len(argv)>1 else None
            args=argv[2:]
            def _opt(flag,default=None):
                for i,a in enumerate(args):
                    if a==flag and i+1<len(args):return args[i+1]
                return default
            def _pos(value_flags=()):
                skip=set()
                for flag in value_flags:
                    for i,a in enumerate(args):
                        if a==flag and i+1<len(args):skip.add(i+1)
                return [a for i,a in enumerate(args) if not a.startswith('-') and i not in skip]

            if sub=='put':
                positional=_pos(('--signature','--name','--version','--registry','--cache-dir'))
                if not positional:
                    print('Usage: pea cache put <package.pelib> [--signature FILE] [--name NAME] [--version VER] [--registry URL] [--cache-dir DIR]');return 1
                result=cache_package(
                    positional[0],_opt('--signature'),name=_opt('--name'),version=_opt('--version'),
                    registry=_opt('--registry','http://127.0.0.1:8788'),cache_dir=_opt('--cache-dir'),
                )
                print(json.dumps(result,indent=2));return 0
            if sub=='get':
                positional=_pos(('--registry','--cache-dir'))
                if not positional:
                    print('Usage: pea cache get <name> [@version] [--registry URL] [--cache-dir DIR]');return 1
                version=positional[1] if len(positional)>1 else None
                result=find_cached(positional[0],version,_opt('--registry'),cache_dir=_opt('--cache-dir'))
                print(json.dumps(result,indent=2));return 0
            if sub=='list':
                print(json.dumps({'entries':list_cached(_opt('--cache-dir'))},indent=2));return 0
            if sub=='remove':
                positional=_pos(('--registry','--cache-dir'))
                if len(positional)<2:
                    print('Usage: pea cache remove <name> <version> [--registry URL] [--cache-dir DIR]');return 1
                print(json.dumps(remove_cached(positional[0],positional[1],_opt('--registry','http://127.0.0.1:8788'),_opt('--cache-dir')),indent=2));return 0
            if sub=='export':
                positional=_pos(('--cache-dir',))
                if not positional:
                    print('Usage: pea cache export <bundle.tar.gz> [--cache-dir DIR]');return 1
                print(json.dumps(export_cache(positional[0],_opt('--cache-dir')),indent=2));return 0
            if sub=='import':
                positional=_pos(('--cache-dir',))
                if not positional:
                    print('Usage: pea cache import <bundle.tar.gz> [--cache-dir DIR]');return 1
                print(json.dumps(import_cache(positional[0],_opt('--cache-dir')),indent=2));return 0
            print('Usage: pea cache put|get|list|remove|export|import ...');return 1

        if c=='workspace':
            from .workspace import init_workspace,add_workspace_member,workspace_members,workspace_graph,workspace_lock
            sub=argv[1] if len(argv)>1 else None
            args=argv[2:]
            def _opt(flag,default=None):
                for i,a in enumerate(args):
                    if a==flag and i+1<len(args):return args[i+1]
                return default
            def _pos(value_flags=()):
                skip=set()
                for flag in value_flags:
                    for i,a in enumerate(args):
                        if a==flag and i+1<len(args):skip.add(i+1)
                return [a for i,a in enumerate(args) if not a.startswith('-') and i not in skip]

            if sub=='init':
                path=_pos()[0] if _pos() else '.'
                created=init_workspace(path,_opt('--name'))
                print(json.dumps({'ok':True,'workspace':str(created)},indent=2));return 0
            if sub=='add':
                positional=_pos()
                if len(positional)<2:
                    print('Usage: pea workspace add <workspace-path> <member-path>');return 1
                print(json.dumps(add_workspace_member(positional[0],positional[1]),indent=2));return 0
            if sub=='list':
                positional=_pos()
                print(json.dumps(workspace_members(positional[0] if positional else '.'),indent=2));return 0
            if sub=='graph':
                positional=_pos()
                report=workspace_graph(positional[0] if positional else '.')
                print(json.dumps(report,indent=2));return 0 if report['ok'] else 1
            if sub=='lock':
                positional=_pos(('--registry','--token'))
                result=workspace_lock(
                    positional[0] if positional else '.',
                    registry_resolve='--registry-resolve' in args,
                    offline='--offline' in args,
                    registry=_opt('--registry'),
                    token=_opt('--token'),
                )
                print(json.dumps(result,indent=2));return 0
            print('Usage: pea workspace init|add|list|graph|lock ...');return 1

        if c=='compile':

            from .compiler import compile_source_to_bytecode

            p=argparse.ArgumentParser(prog='pea compile');p.add_argument('file');p.add_argument('-o','--output');a=p.parse_args(argv[1:])

            src=Path(a.file);out=Path(a.output) if a.output else src.with_suffix('.peac');compile_source_to_bytecode(src.read_text(encoding='utf-8'),str(src)).save(out);print(out);return 0

        if c=='dis':

            from .bytecode import BytecodeModule

            from .disassembler import disassemble

            p=argparse.ArgumentParser(prog='pea dis');p.add_argument('file');a=p.parse_args(argv[1:]);print(disassemble(BytecodeModule.load(a.file)),end='');return 0

        if c=='vm':

            from .bytecode import BytecodeModule

            from .compiler import compile_source_to_bytecode

            from .vm import VirtualMachine

            p=argparse.ArgumentParser(prog='pea vm');p.add_argument('file');p.add_argument('--max-instructions',type=int,default=100000);a=p.parse_args(argv[1:]);path=Path(a.file);m=BytecodeModule.load(path) if path.suffix=='.peac' else compile_source_to_bytecode(path.read_text(encoding='utf-8'),str(path));VirtualMachine(print,a.max_instructions).run(m);return 0

        if c=='optimize':

            from .bytecode_optimizer import (bytecode_optimizer_gate,optimize_bytecode,optimize_report,verify_optimization)

            from .compiler import compile_source_to_bytecode

            p=argparse.ArgumentParser(prog='pea optimize');p.add_argument('file');p.add_argument('-o','--output');p.add_argument('--no-constant-folding',action='store_true');p.add_argument('--no-dead-push-pop',action='store_true');p.add_argument('--no-unreachable-code',action='store_true');p.add_argument('--verify',action='store_true');p.add_argument('--max-instructions',type=int,default=100000);a=p.parse_args(argv[1:]);path=Path(a.file)
            try:module=BytecodeModule.load(path) if path.suffix=='.peac' else compile_source_to_bytecode(path.read_text(encoding='utf-8'),str(path))
            except Exception as e:print(f'Optimize failed: {e}');return 1
            hints={'constant_folding':not a.no_constant_folding,'dead_push_pop':not a.no_dead_push_pop,'unreachable_code':not a.no_unreachable_code};optimized=optimize_bytecode(module,**hints);report=optimize_report(module,**hints)
            if a.verify:
                try:report['parity']=verify_optimization(module,optimized,max_instructions=a.max_instructions)
                except Exception as e:report['parity']={'ok':False,'error':str(e)}
            if a.output:optimized.save(a.output);report['output']=a.output
            print(json.dumps(report,indent=2,default=str));return 0 if bytecode_optimizer_gate(report)['gate']=='PASS' else 1

        if c=='fast':

            from .fast_interpreter import fast_interpreter_gate,fast_interpreter_report

            from .compiler import compile_source_to_bytecode

            p=argparse.ArgumentParser(prog='pea fast');p.add_argument('file');p.add_argument('--verify',action='store_true');p.add_argument('--benchmark',action='store_true');p.add_argument('--optimize',action='store_true');a=p.parse_args(argv[1:]);path=Path(a.file)
            try:module=BytecodeModule.load(path) if path.suffix=='.peac' else compile_source_to_bytecode(path.read_text(encoding='utf-8'),str(path))
            except Exception as e:print(f'Fast run failed: {e}');return 1
            if a.optimize:
                from .bytecode_optimizer import optimize_bytecode

                module=optimize_bytecode(module)
            report=fast_interpreter_report(module,verify=a.verify,benchmark=a.benchmark)
            print(json.dumps(report,indent=2,default=str));return 0 if fast_interpreter_gate(report)['gate']=='PASS' else 1

        if c=='jit':

            from .bytecode import BytecodeModule

            from .bytecode_jit import bytecode_jit_gate,bytecode_jit_report

            from .compiler import compile_source_to_bytecode

            p=argparse.ArgumentParser(prog='pea jit');p.add_argument('file');p.add_argument('--verify',action='store_true');p.add_argument('--benchmark',action='store_true');p.add_argument('--optimize',action='store_true');p.add_argument('--threshold',type=int,default=2);a=p.parse_args(argv[1:]);path=Path(a.file)
            try:module=BytecodeModule.load(path) if path.suffix=='.peac' else compile_source_to_bytecode(path.read_text(encoding='utf-8'),str(path))
            except Exception as e:print(f'JIT run failed: {e}');return 1
            if a.optimize:
                from .bytecode_optimizer import optimize_bytecode

                module=optimize_bytecode(module)
            report=bytecode_jit_report(module,threshold=a.threshold,verify=a.verify,benchmark=a.benchmark)
            print(json.dumps(report,indent=2,default=str));return 0 if bytecode_jit_gate(report)['gate']=='PASS' else 1

        if c=='native':

            from .bytecode import BytecodeModule

            from .compiler import compile_source_to_bytecode

            from .native_backend import compile_native,native_gate,native_report

            p=argparse.ArgumentParser(prog='pea native');p.add_argument('file');p.add_argument('--verify',action='store_true');p.add_argument('--benchmark',action='store_true');p.add_argument('--optimize',action='store_true');p.add_argument('--emit');a=p.parse_args(argv[1:]);path=Path(a.file)
            try:module=BytecodeModule.load(path) if path.suffix=='.peac' else compile_source_to_bytecode(path.read_text(encoding='utf-8'),str(path))
            except Exception as e:print(f'Native run failed: {e}');return 1
            if a.optimize:
                from .bytecode_optimizer import optimize_bytecode

                module=optimize_bytecode(module)
            if a.emit:compile_native(module).save(a.emit)
            report=native_report(module,verify=a.verify,benchmark=a.benchmark)
            print(json.dumps(report,indent=2,default=str));return 0 if native_gate(report)['gate']=='PASS' else 1

        if c=='wasm-backend':

            from .bytecode import BytecodeModule

            from .compiler import compile_source_to_bytecode

            from .wasm_backend import (compile_wasm_backend,wasm_backend_gate,
                wasm_backend_report)

            p=argparse.ArgumentParser(prog='pea wasm-backend');p.add_argument('file');p.add_argument('--verify',action='store_true');p.add_argument('--benchmark',action='store_true');p.add_argument('--optimize',action='store_true');p.add_argument('--emit');p.add_argument('--wat');a=p.parse_args(argv[1:]);path=Path(a.file)
            try:module=BytecodeModule.load(path) if path.suffix=='.peac' else compile_source_to_bytecode(path.read_text(encoding='utf-8'),str(path))
            except Exception as e:print(f'WASM backend run failed: {e}');return 1
            if a.optimize:
                from .bytecode_optimizer import optimize_bytecode

                module=optimize_bytecode(module)
            artifact=compile_wasm_backend(module)
            if a.emit:artifact.save(a.emit)
            if a.wat:artifact.save_wat(a.wat)
            report=wasm_backend_report(module,verify=a.verify,benchmark=a.benchmark)
            print(json.dumps(report,indent=2,default=str));return 0 if wasm_backend_gate(report)['gate']=='PASS' else 1

        if c=='parallel':

            from .bytecode import BytecodeModule

            from .compiler import compile_source_to_bytecode

            from .parallel_runtime import ParallelTask,parallel_gate,parallel_report

            p=argparse.ArgumentParser(prog='pea parallel');p.add_argument('file');p.add_argument('--verify',action='store_true');p.add_argument('--benchmark',action='store_true');p.add_argument('--optimize',action='store_true');p.add_argument('--tasks',type=int,default=3);p.add_argument('--workers',type=int,default=4);a=p.parse_args(argv[1:]);path=Path(a.file)
            try:module=BytecodeModule.load(path) if path.suffix=='.peac' else compile_source_to_bytecode(path.read_text(encoding='utf-8'),str(path))
            except Exception as e:print(f'Parallel run failed: {e}');return 1
            if a.optimize:
                from .bytecode_optimizer import optimize_bytecode

                module=optimize_bytecode(module)
            tasks=tuple(ParallelTask(f'task-{i}',module,{'task_id':i}) for i in range(max(1,a.tasks)))
            report=parallel_report(tasks,verify=a.verify,benchmark=a.benchmark,workers=max(1,a.workers))
            print(json.dumps(report,indent=2,default=str));return 0 if parallel_gate(report)['gate']=='PASS' else 1

        if c=='profiler':

            from .bytecode import BytecodeModule

            from .compiler import compile_source_to_bytecode

            from .runtime_profiler import profiler_gate,profiler_report

            p=argparse.ArgumentParser(prog='pea profiler');p.add_argument('file');p.add_argument('--verify',action='store_true');p.add_argument('--benchmark',action='store_true');p.add_argument('--optimize',action='store_true');p.add_argument('--top',type=int,default=10);p.add_argument('--emit');a=p.parse_args(argv[1:]);path=Path(a.file)
            try:module=BytecodeModule.load(path) if path.suffix=='.peac' else compile_source_to_bytecode(path.read_text(encoding='utf-8'),str(path))
            except Exception as e:print(f'Profiler run failed: {e}');return 1
            if a.optimize:
                from .bytecode_optimizer import optimize_bytecode

                module=optimize_bytecode(module)
            report=profiler_report(module,verify=a.verify,benchmark=a.benchmark,top=max(1,a.top))
            if a.emit:Path(a.emit).write_text(json.dumps(report,indent=2,default=str)+'\n',encoding='utf-8')
            print(json.dumps(report,indent=2,default=str));return 0 if profiler_gate(report)['gate']=='PASS' else 1

        if c=='perf-gate':

            from .bytecode import BytecodeModule

            from .compiler import compile_source_to_bytecode

            from .performance_gates_v4 import performance_gate,performance_gate_report

            p=argparse.ArgumentParser(prog='pea perf-gate');p.add_argument('file');p.add_argument('--iterations',type=int,default=5);p.add_argument('--workers',type=int,default=4);p.add_argument('--emit');a=p.parse_args(argv[1:]);path=Path(a.file)
            try:module=BytecodeModule.load(path) if path.suffix=='.peac' else compile_source_to_bytecode(path.read_text(encoding='utf-8'),str(path))
            except Exception as e:print(f'Performance gate failed: {e}');return 1
            report=performance_gate_report(module,iterations=max(1,a.iterations),workers=max(1,a.workers))
            if a.emit:Path(a.emit).write_text(json.dumps(report,indent=2,default=str)+'\n',encoding='utf-8')
            print(json.dumps(report,indent=2,default=str));return 0 if performance_gate(report)['gate']=='PASS' else 1

        if c=='lsp':

            from .lsp_v2 import LSP_V2_VERSION,LspV2Server,lsp_v2_capabilities,lsp_v2_gate,lsp_v2_report

            p=argparse.ArgumentParser(prog='pea lsp');p.add_argument('file',nargs='?');p.add_argument('--capabilities',action='store_true');p.add_argument('--check',action='store_true');p.add_argument('--symbols',action='store_true');p.add_argument('--hover',nargs=2,type=int,metavar=('LINE','CHAR'));p.add_argument('--emit');a=p.parse_args(argv[1:])
            if a.capabilities:
                print(json.dumps(lsp_v2_capabilities(),indent=2));return 0
            if not a.file:print('lsp requires FILE.pea or --capabilities');return 1
            path=Path(a.file)
            try:text=path.read_text(encoding='utf-8')
            except Exception as e:print(f'LSP v2 failed: {e}');return 1
            server=LspV2Server();uri=path.resolve().as_uri();opened=server.handle_did_open({'textDocument':{'uri':uri,'text':text,'version':1}})
            result={'version':LSP_V2_VERSION,'uri':uri,'diagnostics':opened['diagnostics']}
            if a.symbols:result['symbols']=server.document_symbols(uri)
            if a.hover:result['hover']=server.hover(uri,{'line':a.hover[0],'character':a.hover[1]})
            if a.check:
                report=lsp_v2_report(server);result['report_digest']=report['digest'];result['gate']=lsp_v2_gate(report)['gate']
            if a.emit:Path(a.emit).write_text(json.dumps(result,indent=2,default=str)+'\n',encoding='utf-8')
            print(json.dumps(result,indent=2,default=str));return 0 if not any(item.get('severity')==1 for item in opened['diagnostics']) else 1

        if c=='dap-v2':

            from .dap_v2 import DAP_V2_VERSION,DapV2Session,dap_v2_capabilities,dap_v2_gate,dap_v2_report

            p=argparse.ArgumentParser(prog='pea dap-v2');p.add_argument('file',nargs='?');p.add_argument('--capabilities',action='store_true');p.add_argument('--check',action='store_true');p.add_argument('--breakpoint',type=int,action='append',default=[]);p.add_argument('--emit');a=p.parse_args(argv[1:])
            if a.capabilities:
                print(json.dumps(dap_v2_capabilities(),indent=2));return 0
            if not a.file:print('dap-v2 requires FILE.pea or --capabilities');return 1
            path=Path(a.file)
            try:
                session=DapV2Session();session.initialize();launch=session.launch(path=str(path))
                if a.breakpoint:session.set_breakpoints(str(path),[{'line':line} for line in a.breakpoint])
                status=session.configuration_done();stops=[status];guard=max(1,launch['instruction_count'])
                while not session.terminated and status.get('reason')=='breakpoint' and guard>0:
                    status=session.continue_run();stops.append(status);guard-=1
            except Exception as e:print(f'DAP v2 failed: {e}');return 1
            result={'version':DAP_V2_VERSION,'program':str(path),'verified':launch['verified'],'stops':stops,'output':list(session.output)}
            if a.check:
                report=dap_v2_report(session);result['report_digest']=report['digest'];result['gate']=dap_v2_gate(report)['gate']
            if a.emit:Path(a.emit).write_text(json.dumps(result,indent=2,default=str)+'\n',encoding='utf-8')
            print(json.dumps(result,indent=2,default=str));return 0 if session.terminated else 1

        if c=='semantic':

            from .type_system import SemanticAnalyzer

            files=discover_pea(argv[1:] or ['.']);errors=warnings=0

            for f in files:

                result=SemanticAnalyzer().analyze(Path(f).read_text(encoding='utf-8'),str(f))

                for d in result.diagnostics:print(f'{f}:{d}')

                errors+=sum(x.severity=='error' for x in result.diagnostics);warnings+=sum(x.severity=='warning' for x in result.diagnostics)

            print(f'Semantic analysis: {len(files)} file(s), {errors} error(s), {warnings} warning(s)')

            return 1 if errors else 0

        if c=='typecheck-project':

            from .type_system import analyze_project

            files=discover_pea(argv[1:] or ['.']);report=analyze_project(files);print(json.dumps({'files':report['files'],'function_contracts':len(report['functions']),'record_contracts':len(report['records']),'diagnostics':len(report['diagnostics'])},indent=2));return 1 if report['diagnostics'] else 0

        if c=='typecheck':

            from .type_system import TypeChecker

            files=discover_pea(argv[1:] or ['.']);errors=0

            for f in files:

                result=TypeChecker().check(Path(f).read_text(encoding='utf-8'),str(f))

                for d in result.diagnostics:print(f'{f}:{d}')

                errors+=sum(x.severity=='error' for x in result.diagnostics)

            print(f'Typecheck: {len(files)} file(s), {errors} error(s)')

            return 1 if errors else 0

        if c=='readiness':

            from .readiness import default_report

            report=default_report().to_dict();print(json.dumps(report,indent=2));return 0 if report['ok'] else 1

        if c=='conformance':

            from .conformance import conformance_report

            report=conformance_report();print(json.dumps(report,indent=2));return 0 if report['conformance']['ok'] and report['fuzz']['ok'] else 1

        if c=='conformance-v2':

            from .conformance_suite import conformance_report_v2,conformance_gate_v2

            report=conformance_report_v2();print(json.dumps(report,indent=2));return 0 if conformance_gate_v2(report)['gate']=='PASS' else 1

        if c=='freeze':

            from .core_freeze import core_freeze_report

            report=core_freeze_report();print(json.dumps(report,indent=2));return 0 if report['freeze']['gate']=='PASS' else 1

        if c=='wasm-build':

            from .compiler import compile_source_to_bytecode

            from .wasm import compile_peac_to_wasm

            ip=Path(argv[1]);op=Path(argv[2] if len(argv)>2 else ip.with_suffix('.wasm'));compile_peac_to_wasm(compile_source_to_bytecode(ip.read_text(encoding='utf-8'),str(ip))).save(op);print(op);return 0

        if c=='wasm-inspect':

            from .wasm import inspect_wasm

            print(json.dumps(inspect_wasm(argv[1])['manifest'],indent=2));return 0

        if c=='test':
            import time
            from .native_testing import run_paths,coverage_summary,to_junit_xml
            p=argparse.ArgumentParser(prog='pea test')
            p.add_argument('paths',nargs='*',default=['tests','.'])
            p.add_argument('--filter',help='Filter tests by name pattern')
            p.add_argument('--coverage',action='store_true',help='Show coverage summary')
            p.add_argument('--watch',action='store_true',help='Watch mode (re-run on file changes)')
            p.add_argument('--junit',help='Output JUnit XML to file')
            p.add_argument('--json',action='store_true',help='Output results as JSON')
            p.add_argument('--legacy',action='store_true',help='Run legacy tests (execute .pea files and compare output to .out files)')
            a=p.parse_args(argv[1:])
            if a.legacy:
                # Legacy test mode: run .pea files and compare output to .out files
                files=discover_pea(a.paths)
                failed=0
                results=[]
                for f in files:
                    src=f.read_text(encoding='utf-8')
                    out_file=f.with_suffix('.out')
                    expected=out_file.read_text(encoding='utf-8').splitlines() if out_file.exists() else None
                    out=[]
                    try:
                        execute(src,output=out.append,source_name=str(f),base_dir=f.parent)
                    except Exception as e:
                        out=[f'ERROR: {e}']
                    passed = expected is None or out==expected
                    results.append({'name': f.name, 'file': str(f), 'passed': passed, 'elapsed_ms': 0, 'error': None if passed else 'output mismatch', 'line': 0, 'describe': 'legacy'})
                    if not passed:
                        failed+=1
                        print(f'FAIL {f}: output mismatch')
                        print('Expected:',expected)
                        print('Got:',out)
                    else:
                        print(f'PASS {f}')
                print(f'{len(files)-failed} passed, {failed} failed')
                if a.junit:
                    from .native_testing import to_junit_xml
                    from pealang.native_testing import NativeTestResult
                    native_results = [NativeTestResult(r['name'], r['file'], r['passed'], r['elapsed_ms'], r['error'], r['line'], r['describe']) for r in results]
                    xml=to_junit_xml(native_results)
                    Path(a.junit).write_text(xml,encoding='utf-8')
                    print(f'JUnit XML written to {a.junit}')
                return 1 if failed else 0
            # Native test mode
            files=discover_pea(a.paths);results=run_paths(files,a.filter)
            if a.json:
                print(json.dumps([{
                    'name':r.name,'file':r.file,'passed':r.passed,
                    'elapsed_ms':r.elapsed_ms,'error':r.error,'line':r.line,'describe':r.describe
                } for r in results],indent=2))
            else:
                for r in results:print(('PASS' if r.passed else 'FAIL')+f' {r.name} ({r.elapsed_ms:.1f} ms)'+((' - '+r.error) if r.error else ''))
            if a.coverage:print(json.dumps(coverage_summary(files,results),indent=2))
            if a.junit:
                xml=to_junit_xml(results)
                Path(a.junit).write_text(xml,encoding='utf-8')
                print(f'JUnit XML written to {a.junit}')
            if a.watch:print('Watch mode baseline enabled; rerun pea test --watch after changes in environments without filesystem events.')
            print(f'Tests: {sum(r.passed for r in results)} passed, {sum(not r.passed for r in results)} failed');return 1 if any(not r.passed for r in results) else 0

        if c=='migrate':

            from .migration import migrate_path

            p=argparse.ArgumentParser(prog='pea migrate');p.add_argument('--from',dest='src',required=True);p.add_argument('--to',dest='dst',required=True);p.add_argument('path',nargs='?',default='.');p.add_argument('--check',action='store_true');a=p.parse_args(argv[1:]);changes=migrate_path(a.path,a.src,a.dst,not a.check);print(json.dumps([x.__dict__ for x in changes],indent=2));return 0

        if c=='upgrade':
            from .project import upgrade_project
            p=argparse.ArgumentParser(prog='pea upgrade')
            p.add_argument('path',nargs='?',default='.')
            p.add_argument('--target')
            p.add_argument('--dry-run',action='store_true')
            p.add_argument('--check-lock',action='store_true')
            a=p.parse_args(argv[1:])
            result=upgrade_project(a.path,a.target,a.dry_run)
            if a.check_lock:
                from .project import verify_lock
                try:
                    verify_lock(a.path)
                    result['lock_verified'] = True
                except Exception as e:
                    result['lock_verified'] = False
                    result['lock_error'] = str(e)
            print(json.dumps(result,indent=2))
            return 0 if result.get('applied') or result.get('current') == result.get('target') else 1

        if c=='repl':return repl()

        if c in ('init','new'):
            prog = 'pea new' if c=='new' else 'pea init'
            p=argparse.ArgumentParser(prog=prog)
            p.add_argument('path',nargs='?',default='.')
            p.add_argument('--name')
            p.add_argument('--template',default='default')
            p.add_argument('--var', action='append', default=[], help='Template variables: --var key=value')
            a=p.parse_args(argv[1:])
            vars_dict = {}
            for v in a.var:
                if '=' in v:
                    k, val = v.split('=', 1)
                    vars_dict[k] = val
            print(init_project(a.path, a.name, a.template, vars_dict if vars_dict else None))
            return 0
        if c=='serve-web':
            p=argparse.ArgumentParser(prog='pea serve-web');p.add_argument('file');p.add_argument('--host',default='127.0.0.1');p.add_argument('--port',type=int,default=8080);a=p.parse_args(argv[1:])
            from .interpreter import Interpreter
            from .parser import parse_source
            from pathlib import Path as _P
            src=_P(a.file).read_text(encoding='utf-8'); vm=Interpreter(); vm.run(parse_source(src,str(_P(a.file).resolve())),str(_P(a.file).resolve()))
            app=vm.global_env.values.get('app') or vm.global_env.values.get('application')
            if app is None:
                print('No `app` variable found after running file',file=sys.stderr); return 1
            if not hasattr(app,'serve'):
                print('`app` does not support serve()',file=sys.stderr); return 1
            print(f'Serving {a.file} on http://{a.host}:{a.port}'); app.serve(a.host,a.port); return 0

        if c=='quickstart':
            from .ux import quickstart
            print(quickstart()); return 0
        if c=='scaffold':
            p=argparse.ArgumentParser(prog='pea scaffold',description='Generate a backend or full-stack project skeleton')
            p.add_argument('target',help='framework (fastapi|flask|express|gin|django) or "fullstack"')
            p.add_argument('path',help='output directory')
            p.add_argument('--port',type=int,default=8000)
            p.add_argument('--frontend',default='react')
            p.add_argument('--backend',default='fastapi',help='backend framework for fullstack scaffolds')
            a=p.parse_args(argv[1:])
            from .frameworks import write_scaffold
            fw=a.target.lower();kind='fullstack' if fw=='fullstack' else 'backend'
            framework=fw if kind=='backend' else a.backend.lower()
            name=Path(a.path).resolve().name or 'service'
            out=write_scaffold(name,kind=kind,target_dir=a.path,framework=framework,port=a.port,frontend=a.frontend)
            print(json.dumps(out,indent=2));return 0 if 'error' not in out else 1

        if c=='doctor':

            from .ux import doctor
            p=argparse.ArgumentParser(prog='pea doctor');p.add_argument('path',nargs='?',default='.');a=p.parse_args(argv[1:])
            print(json.dumps(doctor(a.path),indent=2));return 0

        if c in ('health','project-health','check-project'):
            p=argparse.ArgumentParser(prog='pea health')
            p.add_argument('path',nargs='?',default='.')
            p.add_argument('--json',action='store_true')
            p.add_argument('--max-files',type=int,default=50)
            a=p.parse_args(argv[1:])
            from .devx import project_check
            report=project_check(a.path,max_files=a.max_files)
            if a.json:
                print(json.dumps(report,indent=2))
            else:
                totals=report.get('totals',{})
                print(f"Project: {report.get('project','')}")
                print(f"Files: {totals.get('files',0)}  Errors: {totals.get('errors',0)}  Warnings: {totals.get('warnings',0)}  OK: {totals.get('ok',False)}")
                for f in report.get('files',[]):
                    if f.get('diagnostic_count',0) or not f.get('ok',True):
                        print(f"  - {f.get('file')}: health={f.get('health')} errors={f.get('counts',{}).get('error',0)} warnings={f.get('counts',{}).get('warning',0)}")
            return 0 if report.get('totals',{}).get('ok',True) else 1

        if c=='diagnose':
            p=argparse.ArgumentParser(prog='pea diagnose')
            p.add_argument('file')
            p.add_argument('--json',action='store_true')
            a=p.parse_args(argv[1:])
            from .devx import diagnose_source
            try:
                src=Path(a.file).read_text(encoding='utf-8')
                report=diagnose_source(src, str(a.file))
            except Exception as e:
                report={'source':str(a.file),'ok':False,'health':0,'counts':{'error':1,'warning':0,'info':0},'diagnostics':[{'code':'READ','message':str(e),'line':0,'column':0,'severity':'error','origin':'read'}]}
            if a.json:
                print(json.dumps(report,indent=2))
            else:
                counts=report.get('counts',{})
                print(f"Source: {report.get('source','')}")
                print(f"Health: {report.get('health',0)}  Errors: {counts.get('error',0)}  Warnings: {counts.get('warning',0)}  OK: {report.get('ok',False)}")
                for d in report.get('diagnostics',[]):
                    loc=f"{d.get('line',0)}:{d.get('column',0)}" if d.get('line') else ''
                    print(f"  - [{d.get('severity')}] {d.get('code','')} {loc} {d.get('message','')}".rstrip())
            return 0 if report.get('ok',False) else 1

        if c=='help':
            p=argparse.ArgumentParser(prog='pea help');p.add_argument('topic',nargs='?');a=p.parse_args(argv[1:])
            from .help import help as pea_help
            print(pea_help(a.topic));return 0

        if c=='templates':

            from .project import TEMPLATES

            print('\n'.join(sorted(TEMPLATES)));return 0
        if c=='eval':
            p=argparse.ArgumentParser(prog='pea eval');p.add_argument('code',nargs='?');p.add_argument('-e','--expr');p.add_argument('-f','--file');a=p.parse_args(argv[1:])
            src=a.expr or a.code
            if a.file: src=Path(a.file).read_text(encoding='utf-8')
            if not src:print('Usage: pea eval -e "print 1+1" | pea eval -f file.pea',file=sys.stderr);return 2
            execute(src,source_name=a.file or '<eval>');return 0
        if c in ('version','-v'):
            if '--json' in argv[1:]:
                print(json.dumps({'version':__version__},indent=2))
            elif c=='-v' or (len(argv)>1 and argv[1]=='-v'):
                print(f'PeaLang {__version__}')
            elif len(argv)>1:
                # Version for a specific project/library
                path=argv[1]
                root=Path(path).resolve()
                mf,data=load_pea_toml(root)
                name=data['project']['name'];version=data['project']['version']
                print(f'Project "{name}" version: {version}')
            else:
                print(f'PeaLang {__version__}')
            return 0
        if c=='info':
            if len(argv)>1:
                # Package info from registry
                import urllib.request, urllib.error, json as _json

                name=argv[1]
                registry='http://127.0.0.1:8788'
                token=None

                i=2
                while i+1<len(argv):
                    if argv[i]=='--registry':registry=argv[i+1];i+=2;continue
                    if argv[i]=='--token':token=argv[i+1];i+=2;continue
                    i+=1

                url=f'{registry}/api/v1/packages/{name}'
                request=urllib.request.Request(url)
                if token:request.add_header('Authorization','Bearer '+token)
                try:
                    with urllib.request.urlopen(request) as resp:
                        info=_json.loads(resp.read().decode())
                        print(f'Package: {info["name"]}')
                        for v in info.get('versions',[]):
                            print(f'  {v["version"]} (sha256={v["sha256"][:16]}..., published={v.get("published","?")})')
                except urllib.error.HTTPError as e:
                    if e.code==404:
                        print(f'Package {name} not found')
                    else:
                        print(f'Info failed: {e.code} {e.read().decode()}')
                    return 1
                except Exception as e:
                    print(f'Info failed: {e}');return 1

                return 0
            else:
                from .stdlib import stdlib_manifest
                sm=stdlib_manifest();mods=sm.get('modules',sm)
                info={'version':__version__,'stdlib':list(mods.keys()) if isinstance(mods,dict) else mods,'commands':['add','agent-safety','analyze','android-pack','artifact-attestation','audit','benchmark','browse','build','build-v2','cache','capacity-pack','certified-pack','chaos-pack','check','check-project','ci-evidence','clean','cloud-pack','compile','conformance','conformance-v2','dap','dap-v2','data-pack','debug','deps','devex-v2','diagnose','dis','docs','docs-v2','doctor','ecosystem-pack','embedded-delivery','embedded-pack','env','eval','ext','fast','features','finance-pack','fmt','fmt-v3','freeze','game-delivery','game-pack','hash','health','help','info','init','install','ios-pack','jit','keygen','keygen-ed25519','lib','license-review','lint','lint-v3','live-integration','lock','login','logout','lsp','market','maturity-gate','migrate','migrate-v2','mobile-delivery','native','new','observability-pack','openapi','openapi-contract','optimize','outdated','parallel','perf-gate','pilot-evidence','pkg-init','plugin','portal','profile','profiler','project','project-health','publish','quality','quickstart','readiness','registry','release-candidate','release-governance','remove','repl','run','scaffold','sdk','sdk-codegen','search','security-soak','semantic','serve','serve-web','serving-conformance','sign','sign-ed25519','slo-pack','spec','stable-declaration','start','stdlib','support-operations','templates','templates-v2','test','test-v2','tree','trust','typecheck','typecheck-project','uninstall','update','upgrade','verify','verify-ed25519','version','vm','vm-dap','wasm-backend','wasm-build','wasm-inspect','web-openapi','web-pack','workspace']}
                print(json.dumps(info,indent=2));return 0

        if c=='project':print(json.dumps(project_info(argv[1] if len(argv)>1 else '.'),indent=2));return 0

        if c=='add':

            p=argparse.ArgumentParser(prog='pea add');p.add_argument('name');p.add_argument('path');p.add_argument('--project',default='.');a=p.parse_args(argv[1:]);print(json.dumps(add_dependency(a.name,a.path,a.project),indent=2));return 0

        if c=='remove':

            p=argparse.ArgumentParser(prog='pea remove');p.add_argument('name');p.add_argument('--project',default='.');a=p.parse_args(argv[1:]);remove_dependency(a.name,a.project);return 0

        if c=='start':

            mf,data=load_manifest(argv[1] if len(argv)>1 else '.')

            if not mf:raise PeaError('No pea.json found')

            return run_file(mf.parent/data['project']['entry'])

        if c=='vm-dap':

            from .vm_dap import serve;return serve()

        if c=='dap':

            from .dap import serve;return serve()

        if c=='debug':

            from .debugger import DebugSession

            path=Path(argv[1]);d=DebugSession(path.read_text(encoding='utf-8'),str(path),output=print,base_dir=path.parent)

            for x in argv[2:]:

                if x.startswith('--break='):d.add_breakpoint(int(x.split('=',1)[1]))

            print(json.dumps(d.start(),indent=2,default=str));return 0

        if c=='analyze':
            p=argparse.ArgumentParser(prog='pea analyze');p.add_argument('path');p.add_argument('--json',action='store_true');p.add_argument('--head',type=int,default=None);a=p.parse_args(argv[1:])
            from .analysis import profile as _profile, from_csv_text, from_json_text, head as _head
            txt=Path(a.path).read_text(encoding='utf-8')
            try: data=from_json_text(txt)
            except Exception: data=from_csv_text(txt)
            if a.head is not None: data=_head(data,a.head)
            result=_profile(data)
            print(json.dumps(result,indent=2,default=str) if a.json else json.dumps(result,indent=2,default=str));return 0

        if c in ('web-openapi','openapi'):
            p=argparse.ArgumentParser(prog='pea web-openapi');p.add_argument('file');p.add_argument('--title',default='PeaLang App');p.add_argument('--version',dest='ver',default='1.0.0');a=p.parse_args(argv[1:])
            from .interpreter import Interpreter
            from .parser import parse_source
            from .web import PeaWebApp
            src=Path(a.file).read_text(encoding='utf-8'); vm=Interpreter(base_dir=Path(a.file).resolve().parent)
            _orig=PeaWebApp.serve
            try:
                PeaWebApp.serve=lambda self,*aa,**kk: None
                vm.run(parse_source(src,str(Path(a.file).resolve())),str(Path(a.file).resolve()))
            finally:
                PeaWebApp.serve=_orig
            app=vm.global_env.values.get('app') or vm.global_env.values.get('application')
            if app is None or not hasattr(app,'openapi'):
                print('No web app found (define `app = web.app()`)',file=sys.stderr); return 1
            print(json.dumps(app.openapi(a.title,a.ver),indent=2,default=str)); return 0

        if c=='openapi-contract':
            p=argparse.ArgumentParser(prog='pea openapi-contract')
            p.add_argument('file',help='service contract JSON file')
            p.add_argument('--out')
            p.add_argument('--title')
            p.add_argument('--version',dest='ver')
            p.add_argument('--no-errors',action='store_true')
            a=p.parse_args(argv[1:])
            from .frameworks import service_contract_to_openapi
            contract=json.loads(Path(a.file).read_text(encoding='utf-8'))
            spec=service_contract_to_openapi(contract, title=a.title, version=a.ver, include_error_responses=not a.no_errors)
            out=json.dumps(spec, indent=2, sort_keys=True)
            if a.out:
                Path(a.out).write_text(out+'\n', encoding='utf-8')
                print(a.out)
            else:
                print(out)
            return 0 if 'error' not in spec else 1

        if c=='hash':
            p=argparse.ArgumentParser(prog='pea hash');p.add_argument('file');p.add_argument('--algo',default='sha256');a=p.parse_args(argv[1:])
            import hashlib
            h=hashlib.new(a.algo)
            with open(a.file,'rb') as f:
                for chunk in iter(lambda:f.read(65536),b''): h.update(chunk)
            print(h.hexdigest()); return 0

        if c=='env':
            p=argparse.ArgumentParser(prog='pea env');p.add_argument('name',nargs='?');p.add_argument('--keys',action='store_true');a=p.parse_args(argv[1:])
            import os
            if a.keys:
                for k in sorted(os.environ.keys()): print(k)
                return 0
            if not a.name:
                print('Usage: pea env <NAME> | pea env --keys', file=sys.stderr); return 2
            v=os.environ.get(a.name)
            if v is None: return 1
            print(v); return 0

        if c=='tree':
            p=argparse.ArgumentParser(prog='pea tree');p.add_argument('path',nargs='?',default='.');a=p.parse_args(argv[1:])
            files=sorted(str(f) for f in discover_pea([a.path]))
            for f in files: print(f)
            print(f'{len(files)} .pea file(s)'); return 0

        if c=='run':

            p=argparse.ArgumentParser(prog='pea run');p.add_argument('file');p.add_argument('--allow-process',action='store_true');a=p.parse_args(argv[1:]);return run_file(a.file,a.allow_process)

        if c=='fmt':

            p=argparse.ArgumentParser(prog='pea fmt');p.add_argument('paths',nargs='+');p.add_argument('--check',action='store_true');a=p.parse_args(argv[1:]);files=discover_pea(a.paths);changed=0

            for f in files:

                ok=format_file(f,check=a.check)

                if a.check and not ok:print(f);changed+=1

                elif not a.check:print(f'formatted {f}')

            return 1 if a.check and changed else 0

        if c=='fmt-v3':

            from .formatter_v3 import (FormatProfile,format_file_v3,formatter_v3_capabilities,formatter_v3_gate,formatter_v3_report)

            p=argparse.ArgumentParser(prog='pea fmt-v3');p.add_argument('paths',nargs='*');p.add_argument('--capabilities',action='store_true');p.add_argument('--check',action='store_true');p.add_argument('--write',action='store_true');p.add_argument('--indent',type=int,default=4);p.add_argument('--max-line',type=int,default=100);p.add_argument('--brace-style',choices=['same_line','next_line'],default='same_line');p.add_argument('--emit');a=p.parse_args(argv[1:])
            if a.capabilities:
                print(json.dumps(formatter_v3_capabilities(),indent=2));return 0
            if not a.paths:print('fmt-v3 requires PATH... or --capabilities');return 1
            try:profile=FormatProfile(indent_size=a.indent,max_line_length=a.max_line,brace_style=a.brace_style)
            except Exception as e:print(f'Formatter v3 failed: {e}');return 1
            results=[]
            try:
                for f in discover_pea(a.paths):
                    result=format_file_v3(f,profile)
                    if a.write and result.changed:Path(f).write_text(result.formatted,encoding='utf-8')
                    results.append(result)
            except Exception as e:print(f'Formatter v3 failed: {e}');return 1
            report=formatter_v3_report(results,profile);decision=formatter_v3_gate(report);report['decision']=decision
            if a.emit:Path(a.emit).write_text(json.dumps(report,indent=2,default=str)+'\n',encoding='utf-8')
            print(json.dumps(report,indent=2,default=str))
            if a.check:return 0 if decision['gate']=='PASS' and report['changed_count']==0 else 1
            return 0 if decision['gate']=='PASS' else 1

        if c=='lint-v3':

            from .linter_v3 import (LintProfileV3,lint_file_v3,linter_v3_capabilities,lint_v3_gate,lint_v3_report)

            p=argparse.ArgumentParser(prog='pea lint-v3');p.add_argument('paths',nargs='*');p.add_argument('--capabilities',action='store_true');p.add_argument('--check',action='store_true');p.add_argument('--emit');p.add_argument('--max-line',type=int,default=100);p.add_argument('--max-complexity',type=int,default=10);p.add_argument('--fail-on-warning',action='store_true');a=p.parse_args(argv[1:])
            if a.capabilities:
                print(json.dumps(linter_v3_capabilities(),indent=2));return 0
            if not a.paths:print('lint-v3 requires PATH... or --capabilities');return 1
            try:profile=LintProfileV3(max_line_length=a.max_line,max_complexity=a.max_complexity,fail_on_warning=a.fail_on_warning)
            except Exception as e:print(f'Linter v3 failed: {e}');return 1
            try:results=[lint_file_v3(f,profile) for f in discover_pea(a.paths)]
            except Exception as e:print(f'Linter v3 failed: {e}');return 1
            report=lint_v3_report(results,profile);decision=lint_v3_gate(report);report['decision']=decision
            if a.emit:Path(a.emit).write_text(json.dumps(report,indent=2,default=str)+'\n',encoding='utf-8')
            print(json.dumps(report,indent=2,default=str))
            if a.check:return 0 if decision['gate']=='PASS' else 1
            return 0

        if c=='test-v2':

            from .test_framework_v2 import (TestProfileV2,run_test_file_v2,test_framework_v2_capabilities,test_v2_gate,test_v2_report)

            p=argparse.ArgumentParser(prog='pea test-v2');p.add_argument('paths',nargs='*');p.add_argument('--capabilities',action='store_true');p.add_argument('--check',action='store_true');p.add_argument('--emit');p.add_argument('--filter');p.add_argument('--fail-fast',action='store_true');p.add_argument('--max-failures',type=int,default=0);a=p.parse_args(argv[1:])
            if a.capabilities:
                print(json.dumps(test_framework_v2_capabilities(),indent=2));return 0
            if not a.paths:print('test-v2 requires PATH... or --capabilities');return 1
            try:profile=TestProfileV2(filter_text=a.filter or '',fail_fast=a.fail_fast,max_failures=a.max_failures)
            except Exception as e:print(f'Test framework v2 failed: {e}');return 1
            try:results=[run_test_file_v2(f,profile) for f in discover_pea(a.paths)]
            except Exception as e:print(f'Test framework v2 failed: {e}');return 1
            report=test_v2_report(results,profile);decision=test_v2_gate(report);report['decision']=decision
            if a.emit:Path(a.emit).write_text(json.dumps(report,indent=2,default=str)+'\n',encoding='utf-8')
            print(json.dumps(report,indent=2,default=str))
            if a.check:return 0 if decision['gate']=='PASS' else 1
            return 0

        if c=='build-v2':

            from .build_system_v2 import (BuildProfileV2,build_v2_gate,build_v2_report,build_system_v2_capabilities,load_build_state_v2,plan_build_v2,write_build_state_v2)

            p=argparse.ArgumentParser(prog='pea build-v2');p.add_argument('root',nargs='?',default='.');p.add_argument('--capabilities',action='store_true');p.add_argument('--check',action='store_true');p.add_argument('--emit');p.add_argument('--state');p.add_argument('--write-state',action='store_true');p.add_argument('--max-files',type=int,default=500);p.add_argument('--include-tests',action='store_true');p.add_argument('--fail-on-dirty',action='store_true');a=p.parse_args(argv[1:])
            if a.capabilities:
                print(json.dumps(build_system_v2_capabilities(),indent=2));return 0
            try:profile=BuildProfileV2(max_files=a.max_files,include_tests=a.include_tests,fail_on_dirty=a.fail_on_dirty)
            except Exception as e:print(f'Build system v2 failed: {e}');return 1
            state_path=Path(a.state) if a.state else Path(a.root)/'.pea_build_v2.json'
            try:
                state=load_build_state_v2(state_path);plan=plan_build_v2(a.root,profile,state)
                if a.write_state:write_build_state_v2(a.root,plan,state_path)
            except Exception as e:print(f'Build system v2 failed: {e}');return 1
            report=build_v2_report([plan],profile);decision=build_v2_gate(report);report['decision']=decision
            if a.emit:Path(a.emit).write_text(json.dumps(report,indent=2,default=str)+'\n',encoding='utf-8')
            print(json.dumps(report,indent=2,default=str))
            if a.check:return 0 if decision['gate']=='PASS' else 1
            return 0

        if c=='docs-v2':

            from .versioned_docs import (DocsProfileV2,docs_v2_gate,docs_v2_report,load_docs_state_v2,plan_docs_v2,versioned_docs_capabilities,write_docs_state_v2)

            p=argparse.ArgumentParser(prog='pea docs-v2');p.add_argument('root',nargs='?',default='.');p.add_argument('--capabilities',action='store_true');p.add_argument('--check',action='store_true');p.add_argument('--emit');p.add_argument('--state');p.add_argument('--write-state',action='store_true');p.add_argument('--max-files',type=int,default=500);p.add_argument('--include-release-notes',action='store_true');p.add_argument('--no-links',action='store_true');p.add_argument('--fail-on-drift',action='store_true');p.add_argument('--current-version');a=p.parse_args(argv[1:])
            if a.capabilities:
                print(json.dumps(versioned_docs_capabilities(),indent=2));return 0
            try:profile=DocsProfileV2(max_files=a.max_files,include_release_notes=a.include_release_notes,check_links=not a.no_links,fail_on_drift=a.fail_on_drift,current_version=a.current_version or '')
            except Exception as e:print(f'Versioned docs failed: {e}');return 1
            state_path=Path(a.state) if a.state else Path(a.root)/'.pea_docs_v2.json'
            try:
                state=load_docs_state_v2(state_path);plan=plan_docs_v2(a.root,profile,state)
                if a.write_state:write_docs_state_v2(a.root,plan,state_path)
            except Exception as e:print(f'Versioned docs failed: {e}');return 1
            report=docs_v2_report([plan],profile);decision=docs_v2_gate(report);report['decision']=decision
            if a.emit:Path(a.emit).write_text(json.dumps(report,indent=2,default=str)+'\n',encoding='utf-8')
            print(json.dumps(report,indent=2,default=str))
            if a.check:return 0 if decision['gate']=='PASS' else 1
            return 0

        if c=='migrate-v2':

            from .migration_assistants import (MigrationProfileV2,migration_assistants_capabilities,migration_v2_gate,migration_v2_report,plan_migration_v2,load_migration_state_v2,write_migration_state_v2)

            p=argparse.ArgumentParser(prog='pea migrate-v2');p.add_argument('root',nargs='?',default='.');p.add_argument('--capabilities',action='store_true');p.add_argument('--check',action='store_true');p.add_argument('--emit');p.add_argument('--state');p.add_argument('--write-state',action='store_true');p.add_argument('--max-migrations',type=int,default=500);p.add_argument('--include-test-migrations',action='store_true');p.add_argument('--no-check-imports',action='store_true');p.add_argument('--fail-on-dirty',action='store_true');p.add_argument('--current-version');a=p.parse_args(argv[1:])
            if a.capabilities:
                print(json.dumps(migration_assistants_capabilities(),indent=2));return 0
            try:profile=MigrationProfileV2(max_migrations=a.max_migrations,include_test_migrations=a.include_test_migrations,check_imports=not a.no_check_imports,fail_on_dirty=a.fail_on_dirty,current_version=a.current_version or '')
            except Exception as e:print(f'Migration assistants failed: {e}');return 1
            state_path=Path(a.state) if a.state else Path(a.root)/'.pea_migrate_v2.json'
            try:
                state=load_migration_state_v2(state_path);plan=plan_migration_v2(a.root,profile,state)
                if a.write_state:write_migration_state_v2(a.root,plan,state_path)
            except Exception as e:print(f'Migration assistants failed: {e}');return 1
            report=migration_v2_report([plan],profile);decision=migration_v2_gate(report);report['decision']=decision
            if a.emit:Path(a.emit).write_text(json.dumps(report,indent=2,default=str)+'\n',encoding='utf-8')
            print(json.dumps(report,indent=2,default=str))
            if a.check:return 0 if decision['gate']=='PASS' else 1
            return 0

        if c=='templates-v2':

            from .project_templates_v2 import (TemplateProfileV2,project_templates_v2_capabilities,templates_v2_gate,templates_v2_report,plan_project_templates_v2,load_template_state_v2,write_template_state_v2)

            p=argparse.ArgumentParser(prog='pea templates-v2');p.add_argument('root',nargs='?',default='.');p.add_argument('--capabilities',action='store_true');p.add_argument('--check',action='store_true');p.add_argument('--emit');p.add_argument('--state');p.add_argument('--write-state',action='store_true');p.add_argument('--max-templates',type=int,default=500);p.add_argument('--include-community',action='store_true');p.add_argument('--no-check-dependencies',action='store_true');p.add_argument('--fail-on-drift',action='store_true');p.add_argument('--current-version');a=p.parse_args(argv[1:])
            if a.capabilities:
                print(json.dumps(project_templates_v2_capabilities(),indent=2));return 0
            try:profile=TemplateProfileV2(max_templates=a.max_templates,include_community=a.include_community,check_dependencies=not a.no_check_dependencies,fail_on_drift=a.fail_on_drift,current_version=a.current_version or '')
            except Exception as e:print(f'Project templates failed: {e}');return 1
            state_path=Path(a.state) if a.state else Path(a.root)/'.pea_templates_v2.json'
            try:
                state=load_template_state_v2(state_path);plan=plan_project_templates_v2(a.root,profile,state)
                if a.write_state:write_template_state_v2(a.root,plan,state_path)
            except Exception as e:print(f'Project templates failed: {e}');return 1
            report=templates_v2_report([plan],profile);decision=templates_v2_gate(report);report['decision']=decision
            if a.emit:Path(a.emit).write_text(json.dumps(report,indent=2,default=str)+'\n',encoding='utf-8')
            print(json.dumps(report,indent=2,default=str))
            if a.check:return 0 if decision['gate']=='PASS' else 1
            return 0

        if c=='devex-v2':

            from .devex_v2 import (DevExProfileV2,devex_v2_capabilities,devex_v2_gate,devex_v2_report,plan_devex_v2,load_devex_state_v2,write_devex_state_v2)

            p=argparse.ArgumentParser(prog='pea devex-v2');p.add_argument('root',nargs='?',default='.');p.add_argument('--capabilities',action='store_true');p.add_argument('--check',action='store_true');p.add_argument('--emit');p.add_argument('--state');p.add_argument('--write-state',action='store_true');p.add_argument('--max-tools',type=int,default=500);p.add_argument('--include-experimental',action='store_true');p.add_argument('--no-check-evidence',action='store_true');p.add_argument('--fail-on-incomplete',action='store_true');p.add_argument('--current-version');a=p.parse_args(argv[1:])
            if a.capabilities:
                print(json.dumps(devex_v2_capabilities(),indent=2));return 0
            try:profile=DevExProfileV2(max_tools=a.max_tools,include_experimental=a.include_experimental,check_evidence=not a.no_check_evidence,fail_on_incomplete=a.fail_on_incomplete,current_version=a.current_version or '')
            except Exception as e:print(f'Developer experience failed: {e}');return 1
            state_path=Path(a.state) if a.state else Path(a.root)/'.pea_devex_v2.json'
            try:
                state=load_devex_state_v2(state_path);plan=plan_devex_v2(a.root,profile,state)
                if a.write_state:write_devex_state_v2(a.root,plan,state_path)
            except Exception as e:print(f'Developer experience failed: {e}');return 1
            report=devex_v2_report([plan],profile);decision=devex_v2_gate(report);report['decision']=decision
            if a.emit:Path(a.emit).write_text(json.dumps(report,indent=2,default=str)+'\n',encoding='utf-8')
            print(json.dumps(report,indent=2,default=str))
            if a.check:return 0 if decision['gate']=='PASS' else 1
            return 0

        if c=='finance-pack':

            from .finance_pack import (FinanceProfileV2,finance_pack_capabilities,finance_pack_gate,finance_pack_report,plan_finance_pack,load_finance_state_v2,write_finance_state_v2)

            p=argparse.ArgumentParser(prog='pea finance-pack');p.add_argument('root',nargs='?',default='.');p.add_argument('--capabilities',action='store_true');p.add_argument('--check',action='store_true');p.add_argument('--emit');p.add_argument('--state');p.add_argument('--write-state',action='store_true');p.add_argument('--max-artifacts',type=int,default=500);p.add_argument('--include-sandbox',action='store_true');p.add_argument('--no-check-interop',action='store_true');p.add_argument('--no-check-audit',action='store_true');p.add_argument('--fail-on-incomplete',action='store_true');p.add_argument('--current-version');a=p.parse_args(argv[1:])
            if a.capabilities:
                print(json.dumps(finance_pack_capabilities(),indent=2));return 0
            try:profile=FinanceProfileV2(max_artifacts=a.max_artifacts,include_sandbox=a.include_sandbox,check_interop=not a.no_check_interop,check_audit=not a.no_check_audit,fail_on_incomplete=a.fail_on_incomplete,current_version=a.current_version or '')
            except Exception as e:print(f'Finance pack failed: {e}');return 1
            state_path=Path(a.state) if a.state else Path(a.root)/'.pea_finance_pack.json'
            try:
                state=load_finance_state_v2(state_path);plan=plan_finance_pack(a.root,profile,state)
                if a.write_state:write_finance_state_v2(a.root,plan,state_path)
            except Exception as e:print(f'Finance pack failed: {e}');return 1
            report=finance_pack_report([plan],profile);decision=finance_pack_gate(report);report['decision']=decision
            if a.emit:Path(a.emit).write_text(json.dumps(report,indent=2,default=str)+'\n',encoding='utf-8')
            print(json.dumps(report,indent=2,default=str))
            if a.check:return 0 if decision['gate']=='PASS' else 1
            return 0

        if c=='data-pack':

            from .data_science_pack import (DataProfileV2,data_pack_capabilities,data_pack_gate,data_pack_report,plan_data_pack,load_data_state_v2,write_data_state_v2)

            p=argparse.ArgumentParser(prog='pea data-pack');p.add_argument('root',nargs='?',default='.');p.add_argument('--capabilities',action='store_true');p.add_argument('--check',action='store_true');p.add_argument('--emit');p.add_argument('--state');p.add_argument('--write-state',action='store_true');p.add_argument('--max-workflows',type=int,default=500);p.add_argument('--include-preview',action='store_true');p.add_argument('--no-check-parity',action='store_true');p.add_argument('--no-check-benchmarks',action='store_true');p.add_argument('--fail-on-incomplete',action='store_true');p.add_argument('--current-version');a=p.parse_args(argv[1:])
            if a.capabilities:
                print(json.dumps(data_pack_capabilities(),indent=2));return 0
            try:profile=DataProfileV2(max_workflows=a.max_workflows,include_preview=a.include_preview,check_parity=not a.no_check_parity,check_benchmarks=not a.no_check_benchmarks,fail_on_incomplete=a.fail_on_incomplete,current_version=a.current_version or '')
            except Exception as e:print(f'Data pack failed: {e}');return 1
            state_path=Path(a.state) if a.state else Path(a.root)/'.pea_data_pack.json'
            try:
                state=load_data_state_v2(state_path);plan=plan_data_pack(a.root,profile,state)
                if a.write_state:write_data_state_v2(a.root,plan,state_path)
            except Exception as e:print(f'Data pack failed: {e}');return 1
            report=data_pack_report([plan],profile);decision=data_pack_gate(report);report['decision']=decision
            if a.emit:Path(a.emit).write_text(json.dumps(report,indent=2,default=str)+'\n',encoding='utf-8')
            print(json.dumps(report,indent=2,default=str))
            if a.check:return 0 if decision['gate']=='PASS' else 1
            return 0

        if c=='web-pack':

            from .web_pack import (WebProfileV2,web_pack_capabilities,web_pack_gate,web_pack_report,plan_web_pack,load_web_state_v2,write_web_state_v2)

            p=argparse.ArgumentParser(prog='pea web-pack');p.add_argument('root',nargs='?',default='.');p.add_argument('--capabilities',action='store_true');p.add_argument('--check',action='store_true');p.add_argument('--emit');p.add_argument('--state');p.add_argument('--write-state',action='store_true');p.add_argument('--max-apps',type=int,default=500);p.add_argument('--include-canary',action='store_true');p.add_argument('--no-check-dsl',action='store_true');p.add_argument('--no-check-interop',action='store_true');p.add_argument('--fail-on-incomplete',action='store_true');p.add_argument('--current-version');a=p.parse_args(argv[1:])
            if a.capabilities:
                print(json.dumps(web_pack_capabilities(),indent=2));return 0
            try:profile=WebProfileV2(max_apps=a.max_apps,include_canary=a.include_canary,check_dsl=not a.no_check_dsl,check_interop=not a.no_check_interop,fail_on_incomplete=a.fail_on_incomplete,current_version=a.current_version or '')
            except Exception as e:print(f'Web pack failed: {e}');return 1
            state_path=Path(a.state) if a.state else Path(a.root)/'.pea_web_pack.json'
            try:
                state=load_web_state_v2(state_path);plan=plan_web_pack(a.root,profile,state)
                if a.write_state:write_web_state_v2(a.root,plan,state_path)
            except Exception as e:print(f'Web pack failed: {e}');return 1
            report=web_pack_report([plan],profile);decision=web_pack_gate(report);report['decision']=decision
            if a.emit:Path(a.emit).write_text(json.dumps(report,indent=2,default=str)+'\n',encoding='utf-8')
            print(json.dumps(report,indent=2,default=str))
            if a.check:return 0 if decision['gate']=='PASS' else 1
            return 0

        if c=='android-pack':

            from .android_pack import (AndroidProfileV2,android_pack_capabilities,android_pack_gate,android_pack_report,plan_android_pack,load_android_state_v2,write_android_state_v2)

            p=argparse.ArgumentParser(prog='pea android-pack');p.add_argument('root',nargs='?',default='.');p.add_argument('--capabilities',action='store_true');p.add_argument('--check',action='store_true');p.add_argument('--emit');p.add_argument('--state');p.add_argument('--write-state',action='store_true');p.add_argument('--max-apps',type=int,default=500);p.add_argument('--include-preview',action='store_true');p.add_argument('--no-check-lifecycle',action='store_true');p.add_argument('--no-check-jvm',action='store_true');p.add_argument('--no-check-gradle',action='store_true');p.add_argument('--fail-on-incomplete',action='store_true');p.add_argument('--current-version');a=p.parse_args(argv[1:])
            if a.capabilities:
                print(json.dumps(android_pack_capabilities(),indent=2));return 0
            try:profile=AndroidProfileV2(max_apps=a.max_apps,include_preview=a.include_preview,check_lifecycle=not a.no_check_lifecycle,check_jvm=not a.no_check_jvm,check_gradle=not a.no_check_gradle,fail_on_incomplete=a.fail_on_incomplete,current_version=a.current_version or '')
            except Exception as e:print(f'Android pack failed: {e}');return 1
            state_path=Path(a.state) if a.state else Path(a.root)/'.pea_android_pack.json'
            try:
                state=load_android_state_v2(state_path);plan=plan_android_pack(a.root,profile,state)
                if a.write_state:write_android_state_v2(a.root,plan,state_path)
            except Exception as e:print(f'Android pack failed: {e}');return 1
            report=android_pack_report([plan],profile);decision=android_pack_gate(report);report['decision']=decision
            if a.emit:Path(a.emit).write_text(json.dumps(report,indent=2,default=str)+'\n',encoding='utf-8')
            print(json.dumps(report,indent=2,default=str))
            if a.check:return 0 if decision['gate']=='PASS' else 1
            return 0

        if c=='ios-pack':

            from .ios_pack import (IOSProfileV2,ios_pack_capabilities,ios_pack_gate,ios_pack_report,plan_ios_pack,load_ios_state_v2,write_ios_state_v2)

            p=argparse.ArgumentParser(prog='pea ios-pack');p.add_argument('root',nargs='?',default='.');p.add_argument('--capabilities',action='store_true');p.add_argument('--check',action='store_true');p.add_argument('--emit');p.add_argument('--state');p.add_argument('--write-state',action='store_true');p.add_argument('--max-apps',type=int,default=500);p.add_argument('--include-preview',action='store_true');p.add_argument('--no-check-swift',action='store_true');p.add_argument('--no-check-objc',action='store_true');p.add_argument('--no-check-xcframework',action='store_true');p.add_argument('--no-check-templates',action='store_true');p.add_argument('--fail-on-incomplete',action='store_true');p.add_argument('--current-version');a=p.parse_args(argv[1:])
            if a.capabilities:
                print(json.dumps(ios_pack_capabilities(),indent=2));return 0
            try:profile=IOSProfileV2(max_apps=a.max_apps,include_preview=a.include_preview,check_swift=not a.no_check_swift,check_objc=not a.no_check_objc,check_xcframework=not a.no_check_xcframework,check_templates=not a.no_check_templates,fail_on_incomplete=a.fail_on_incomplete,current_version=a.current_version or '')
            except Exception as e:print(f'iOS pack failed: {e}');return 1
            state_path=Path(a.state) if a.state else Path(a.root)/'.pea_ios_pack.json'
            try:
                state=load_ios_state_v2(state_path);plan=plan_ios_pack(a.root,profile,state)
                if a.write_state:write_ios_state_v2(a.root,plan,state_path)
            except Exception as e:print(f'iOS pack failed: {e}');return 1
            report=ios_pack_report([plan],profile);decision=ios_pack_gate(report);report['decision']=decision
            if a.emit:Path(a.emit).write_text(json.dumps(report,indent=2,default=str)+'\n',encoding='utf-8')
            print(json.dumps(report,indent=2,default=str))
            if a.check:return 0 if decision['gate']=='PASS' else 1
            return 0

        if c=='game-pack':

            from .game_pack import (GameProfileV2,game_pack_capabilities,game_pack_gate,game_pack_report,plan_game_pack,load_game_state_v2,write_game_state_v2)

            p=argparse.ArgumentParser(prog='pea game-pack');p.add_argument('root',nargs='?',default='.');p.add_argument('--capabilities',action='store_true');p.add_argument('--check',action='store_true');p.add_argument('--emit');p.add_argument('--state');p.add_argument('--write-state',action='store_true');p.add_argument('--max-games',type=int,default=500);p.add_argument('--include-preview',action='store_true');p.add_argument('--no-check-runtime',action='store_true');p.add_argument('--no-check-ecs',action='store_true');p.add_argument('--no-check-engine',action='store_true');p.add_argument('--no-check-hot-reload',action='store_true');p.add_argument('--no-check-input',action='store_true');p.add_argument('--no-check-render',action='store_true');p.add_argument('--fail-on-incomplete',action='store_true');p.add_argument('--current-version');a=p.parse_args(argv[1:])
            if a.capabilities:
                print(json.dumps(game_pack_capabilities(),indent=2));return 0
            try:profile=GameProfileV2(max_games=a.max_games,include_preview=a.include_preview,check_runtime=not a.no_check_runtime,check_ecs=not a.no_check_ecs,check_engine=not a.no_check_engine,check_hot_reload=not a.no_check_hot_reload,check_input=not a.no_check_input,check_render=not a.no_check_render,fail_on_incomplete=a.fail_on_incomplete,current_version=a.current_version or '')
            except Exception as e:print(f'Game pack failed: {e}');return 1
            state_path=Path(a.state) if a.state else Path(a.root)/'.pea_game_pack.json'
            try:
                state=load_game_state_v2(state_path);plan=plan_game_pack(a.root,profile,state)
                if a.write_state:write_game_state_v2(a.root,plan,state_path)
            except Exception as e:print(f'Game pack failed: {e}');return 1
            report=game_pack_report([plan],profile);decision=game_pack_gate(report);report['decision']=decision
            if a.emit:Path(a.emit).write_text(json.dumps(report,indent=2,default=str)+'\n',encoding='utf-8')
            print(json.dumps(report,indent=2,default=str))
            if a.check:return 0 if decision['gate']=='PASS' else 1
            return 0

        if c=='embedded-pack':

            from .embedded_pack import (EmbeddedProfileV2,embedded_pack_capabilities,embedded_pack_gate,embedded_pack_report,plan_embedded_pack,load_embedded_state_v2,write_embedded_state_v2)

            p=argparse.ArgumentParser(prog='pea embedded-pack');p.add_argument('root',nargs='?',default='.');p.add_argument('--capabilities',action='store_true');p.add_argument('--check',action='store_true');p.add_argument('--emit');p.add_argument('--state');p.add_argument('--write-state',action='store_true');p.add_argument('--max-firmware',type=int,default=500);p.add_argument('--include-preview',action='store_true');p.add_argument('--no-check-native',action='store_true');p.add_argument('--no-check-c-abi',action='store_true');p.add_argument('--no-check-rtos',action='store_true');p.add_argument('--no-check-static',action='store_true');p.add_argument('--no-check-bus',action='store_true');p.add_argument('--no-check-safety',action='store_true');p.add_argument('--no-check-memory',action='store_true');p.add_argument('--no-check-signed',action='store_true');p.add_argument('--fail-on-incomplete',action='store_true');p.add_argument('--current-version');a=p.parse_args(argv[1:])
            if a.capabilities:
                print(json.dumps(embedded_pack_capabilities(),indent=2));return 0
            try:profile=EmbeddedProfileV2(max_firmware=a.max_firmware,include_preview=a.include_preview,check_native=not a.no_check_native,check_c_abi=not a.no_check_c_abi,check_rtos=not a.no_check_rtos,check_static=not a.no_check_static,check_bus=not a.no_check_bus,check_safety=not a.no_check_safety,check_memory=not a.no_check_memory,check_signed=not a.no_check_signed,fail_on_incomplete=a.fail_on_incomplete,current_version=a.current_version or '')
            except Exception as e:print(f'Embedded pack failed: {e}');return 1
            state_path=Path(a.state) if a.state else Path(a.root)/'.pea_embedded_pack.json'
            try:
                state=load_embedded_state_v2(state_path);plan=plan_embedded_pack(a.root,profile,state)
                if a.write_state:write_embedded_state_v2(a.root,plan,state_path)
            except Exception as e:print(f'Embedded pack failed: {e}');return 1
            report=embedded_pack_report([plan],profile);decision=embedded_pack_gate(report);report['decision']=decision
            if a.emit:Path(a.emit).write_text(json.dumps(report,indent=2,default=str)+'\n',encoding='utf-8')
            print(json.dumps(report,indent=2,default=str))
            if a.check:return 0 if decision['gate']=='PASS' else 1
            return 0

        if c=='cloud-pack':

            from .cloud_pack import (CloudProfileV2,cloud_pack_capabilities,cloud_pack_gate,cloud_pack_report,plan_cloud_pack,load_cloud_state_v2,write_cloud_state_v2)

            p=argparse.ArgumentParser(prog='pea cloud-pack');p.add_argument('root',nargs='?',default='.');p.add_argument('--capabilities',action='store_true');p.add_argument('--check',action='store_true');p.add_argument('--emit');p.add_argument('--state');p.add_argument('--write-state',action='store_true');p.add_argument('--max-deployments',type=int,default=500);p.add_argument('--include-preview',action='store_true');p.add_argument('--no-check-container',action='store_true');p.add_argument('--no-check-orchestration',action='store_true');p.add_argument('--no-check-pipeline',action='store_true');p.add_argument('--no-check-observability',action='store_true');p.add_argument('--no-check-iam',action='store_true');p.add_argument('--no-check-source',action='store_true');p.add_argument('--no-check-lockfile',action='store_true');p.add_argument('--no-check-signed',action='store_true');p.add_argument('--no-check-drift',action='store_true');p.add_argument('--fail-on-incomplete',action='store_true');p.add_argument('--current-version');a=p.parse_args(argv[1:])
            if a.capabilities:
                print(json.dumps(cloud_pack_capabilities(),indent=2));return 0
            try:profile=CloudProfileV2(max_deployments=a.max_deployments,include_preview=a.include_preview,check_container=not a.no_check_container,check_orchestration=not a.no_check_orchestration,check_pipeline=not a.no_check_pipeline,check_observability=not a.no_check_observability,check_iam=not a.no_check_iam,check_source=not a.no_check_source,check_lockfile=not a.no_check_lockfile,check_signed=not a.no_check_signed,check_drift=not a.no_check_drift,fail_on_incomplete=a.fail_on_incomplete,current_version=a.current_version or '')
            except Exception as e:print(f'Cloud pack failed: {e}');return 1
            state_path=Path(a.state) if a.state else Path(a.root)/'.pea_cloud_pack.json'
            try:
                state=load_cloud_state_v2(state_path);plan=plan_cloud_pack(a.root,profile,state)
                if a.write_state:write_cloud_state_v2(a.root,plan,state_path)
            except Exception as e:print(f'Cloud pack failed: {e}');return 1
            report=cloud_pack_report([plan],profile);decision=cloud_pack_gate(report);report['decision']=decision
            if a.emit:Path(a.emit).write_text(json.dumps(report,indent=2,default=str)+'\n',encoding='utf-8')
            print(json.dumps(report,indent=2,default=str))
            if a.check:return 0 if decision['gate']=='PASS' else 1
            return 0

        if c=='ecosystem-pack':

            from .ecosystem_pack import (EcosystemProfileV2,ecosystem_pack_capabilities,ecosystem_pack_gate,ecosystem_pack_report,plan_ecosystem_pack,load_ecosystem_state_v2,write_ecosystem_state_v2)

            p=argparse.ArgumentParser(prog='pea ecosystem-pack');p.add_argument('root',nargs='?',default='.');p.add_argument('--capabilities',action='store_true');p.add_argument('--check',action='store_true');p.add_argument('--emit');p.add_argument('--state');p.add_argument('--write-state',action='store_true');p.add_argument('--max-entries',type=int,default=500);p.add_argument('--include-preview',action='store_true');p.add_argument('--no-check-python',action='store_true');p.add_argument('--no-check-javascript',action='store_true');p.add_argument('--no-check-java',action='store_true');p.add_argument('--no-check-go',action='store_true');p.add_argument('--no-check-rust',action='store_true');p.add_argument('--no-check-sql',action='store_true');p.add_argument('--no-check-registry',action='store_true');p.add_argument('--no-check-metadata',action='store_true');p.add_argument('--no-check-signature',action='store_true');p.add_argument('--no-check-lockfile',action='store_true');p.add_argument('--fail-on-incomplete',action='store_true');p.add_argument('--current-version');a=p.parse_args(argv[1:])
            if a.capabilities:
                print(json.dumps(ecosystem_pack_capabilities(),indent=2));return 0
            try:profile=EcosystemProfileV2(max_entries=a.max_entries,include_preview=a.include_preview,check_python=not a.no_check_python,check_javascript=not a.no_check_javascript,check_java=not a.no_check_java,check_go=not a.no_check_go,check_rust=not a.no_check_rust,check_sql=not a.no_check_sql,check_registry=not a.no_check_registry,check_metadata=not a.no_check_metadata,check_signature=not a.no_check_signature,check_lockfile=not a.no_check_lockfile,fail_on_incomplete=a.fail_on_incomplete,current_version=a.current_version or '')
            except Exception as e:print(f'Ecosystem pack failed: {e}');return 1
            state_path=Path(a.state) if a.state else Path(a.root)/'.pea_ecosystem_pack.json'
            try:
                state=load_ecosystem_state_v2(state_path);plan=plan_ecosystem_pack(a.root,profile,state)
                if a.write_state:write_ecosystem_state_v2(a.root,plan,state_path)
            except Exception as e:print(f'Ecosystem pack failed: {e}');return 1
            report=ecosystem_pack_report([plan],profile);decision=ecosystem_pack_gate(report);report['decision']=decision
            if a.emit:Path(a.emit).write_text(json.dumps(report,indent=2,default=str)+'\n',encoding='utf-8')
            print(json.dumps(report,indent=2,default=str))
            if a.check:return 0 if decision['gate']=='PASS' else 1
            return 0

        if c=='certified-pack':

            from .certified_pack import (CertifiedProfileV2,certified_pack_capabilities,certified_pack_gate,certified_pack_report,plan_certified_pack,load_certified_state_v2,write_certified_state_v2)

            p=argparse.ArgumentParser(prog='pea certified-pack');p.add_argument('root',nargs='?',default='.');p.add_argument('--capabilities',action='store_true');p.add_argument('--check',action='store_true');p.add_argument('--emit');p.add_argument('--state');p.add_argument('--write-state',action='store_true');p.add_argument('--max-entries',type=int,default=500);p.add_argument('--include-preview',action='store_true');p.add_argument('--no-check-signature',action='store_true');p.add_argument('--no-check-provenance',action='store_true');p.add_argument('--no-check-conformance',action='store_true');p.add_argument('--no-check-reproducible',action='store_true');p.add_argument('--no-check-lockfile',action='store_true');p.add_argument('--no-check-registry',action='store_true');p.add_argument('--no-check-migration',action='store_true');p.add_argument('--fail-on-incomplete',action='store_true');p.add_argument('--current-version');a=p.parse_args(argv[1:])
            if a.capabilities:
                print(json.dumps(certified_pack_capabilities(),indent=2));return 0
            try:profile=CertifiedProfileV2(max_entries=a.max_entries,include_preview=a.include_preview,check_signature=not a.no_check_signature,check_provenance=not a.no_check_provenance,check_conformance=not a.no_check_conformance,check_reproducible=not a.no_check_reproducible,check_lockfile=not a.no_check_lockfile,check_registry=not a.no_check_registry,check_migration=not a.no_check_migration,fail_on_incomplete=a.fail_on_incomplete,current_version=a.current_version or '')
            except Exception as e:print(f'Certified pack failed: {e}');return 1
            state_path=Path(a.state) if a.state else Path(a.root)/'.pea_certified_pack.json'
            try:
                state=load_certified_state_v2(state_path);plan=plan_certified_pack(a.root,profile,state)
                if a.write_state:write_certified_state_v2(a.root,plan,state_path)
            except Exception as e:print(f'Certified pack failed: {e}');return 1
            report=certified_pack_report([plan],profile);decision=certified_pack_gate(report);report['decision']=decision
            if a.emit:Path(a.emit).write_text(json.dumps(report,indent=2,default=str)+'\n',encoding='utf-8')
            print(json.dumps(report,indent=2,default=str))
            if a.check:return 0 if decision['gate']=='PASS' else 1
            return 0

        if c=='observability-pack':

            from .observability_pack import (ObservabilityProfileV2,observability_pack_capabilities,observability_pack_gate,observability_pack_report,plan_observability_pack,load_observability_state_v2,write_observability_state_v2)

            p=argparse.ArgumentParser(prog='pea observability-pack');p.add_argument('root',nargs='?',default='.');p.add_argument('--capabilities',action='store_true');p.add_argument('--check',action='store_true');p.add_argument('--emit');p.add_argument('--state');p.add_argument('--write-state',action='store_true');p.add_argument('--max-entries',type=int,default=500);p.add_argument('--include-preview',action='store_true');p.add_argument('--no-check-trace',action='store_true');p.add_argument('--no-check-metric',action='store_true');p.add_argument('--no-check-log',action='store_true');p.add_argument('--no-check-slo',action='store_true');p.add_argument('--no-check-alert',action='store_true');p.add_argument('--no-check-runbook',action='store_true');p.add_argument('--no-check-dashboard',action='store_true');p.add_argument('--fail-on-incomplete',action='store_true');p.add_argument('--current-version');a=p.parse_args(argv[1:])
            if a.capabilities:
                print(json.dumps(observability_pack_capabilities(),indent=2));return 0
            try:profile=ObservabilityProfileV2(max_entries=a.max_entries,include_preview=a.include_preview,check_trace=not a.no_check_trace,check_metric=not a.no_check_metric,check_log=not a.no_check_log,check_slo=not a.no_check_slo,check_alert=not a.no_check_alert,check_runbook=not a.no_check_runbook,check_dashboard=not a.no_check_dashboard,fail_on_incomplete=a.fail_on_incomplete,current_version=a.current_version or '')
            except Exception as e:print(f'Observability pack failed: {e}');return 1
            state_path=Path(a.state) if a.state else Path(a.root)/'.pea_observability_pack.json'
            try:
                state=load_observability_state_v2(state_path);plan=plan_observability_pack(a.root,profile,state)
                if a.write_state:write_observability_state_v2(a.root,plan,state_path)
            except Exception as e:print(f'Observability pack failed: {e}');return 1
            report=observability_pack_report([plan],profile);decision=observability_pack_gate(report);report['decision']=decision
            if a.emit:Path(a.emit).write_text(json.dumps(report,indent=2,default=str)+'\n',encoding='utf-8')
            print(json.dumps(report,indent=2,default=str))
            if a.check:return 0 if decision['gate']=='PASS' else 1
            return 0

        if c=='slo-pack':

            from .slo_pack import (SloProfileV2,slo_pack_capabilities,slo_pack_gate,slo_pack_report,plan_slo_pack,load_slo_state_v2,write_slo_state_v2)

            p=argparse.ArgumentParser(prog='pea slo-pack');p.add_argument('root',nargs='?',default='.');p.add_argument('--capabilities',action='store_true');p.add_argument('--check',action='store_true');p.add_argument('--emit');p.add_argument('--state');p.add_argument('--write-state',action='store_true');p.add_argument('--max-entries',type=int,default=500);p.add_argument('--include-preview',action='store_true');p.add_argument('--no-check-budget',action='store_true');p.add_argument('--no-check-drill',action='store_true');p.add_argument('--no-check-escalation',action='store_true');p.add_argument('--no-check-postmortem',action='store_true');p.add_argument('--no-check-route',action='store_true');p.add_argument('--no-check-runbook',action='store_true');p.add_argument('--no-check-slo',action='store_true');p.add_argument('--fail-on-incomplete',action='store_true');p.add_argument('--current-version');a=p.parse_args(argv[1:])
            if a.capabilities:
                print(json.dumps(slo_pack_capabilities(),indent=2));return 0
            try:profile=SloProfileV2(max_entries=a.max_entries,include_preview=a.include_preview,check_budget=not a.no_check_budget,check_drill=not a.no_check_drill,check_escalation=not a.no_check_escalation,check_postmortem=not a.no_check_postmortem,check_route=not a.no_check_route,check_runbook=not a.no_check_runbook,check_slo=not a.no_check_slo,fail_on_incomplete=a.fail_on_incomplete,current_version=a.current_version or '')
            except Exception as e:print(f'SLO pack failed: {e}');return 1
            state_path=Path(a.state) if a.state else Path(a.root)/'.pea_slo_pack.json'
            try:
                state=load_slo_state_v2(state_path);plan=plan_slo_pack(a.root,profile,state)
                if a.write_state:write_slo_state_v2(a.root,plan,state_path)
            except Exception as e:print(f'SLO pack failed: {e}');return 1
            report=slo_pack_report([plan],profile);decision=slo_pack_gate(report);report['decision']=decision
            if a.emit:Path(a.emit).write_text(json.dumps(report,indent=2,default=str)+'\n',encoding='utf-8')
            print(json.dumps(report,indent=2,default=str))
            if a.check:return 0 if decision['gate']=='PASS' else 1
            return 0

        if c=='chaos-pack':

            from .chaos_pack import (ChaosProfileV2,chaos_pack_capabilities,chaos_pack_gate,chaos_pack_report,plan_chaos_pack,load_chaos_state_v2,write_chaos_state_v2)

            p=argparse.ArgumentParser(prog='pea chaos-pack');p.add_argument('root',nargs='?',default='.');p.add_argument('--capabilities',action='store_true');p.add_argument('--check',action='store_true');p.add_argument('--emit');p.add_argument('--state');p.add_argument('--write-state',action='store_true');p.add_argument('--max-entries',type=int,default=500);p.add_argument('--include-preview',action='store_true');p.add_argument('--no-check-steady',action='store_true');p.add_argument('--no-check-hypothesis',action='store_true');p.add_argument('--no-check-blast',action='store_true');p.add_argument('--no-check-abort',action='store_true');p.add_argument('--no-check-rollback',action='store_true');p.add_argument('--no-check-game-day',action='store_true');p.add_argument('--no-check-report',action='store_true');p.add_argument('--fail-on-incomplete',action='store_true');p.add_argument('--current-version');a=p.parse_args(argv[1:])
            if a.capabilities:
                print(json.dumps(chaos_pack_capabilities(),indent=2));return 0
            try:profile=ChaosProfileV2(max_entries=a.max_entries,include_preview=a.include_preview,check_steady=not a.no_check_steady,check_hypothesis=not a.no_check_hypothesis,check_blast=not a.no_check_blast,check_abort=not a.no_check_abort,check_rollback=not a.no_check_rollback,check_game_day=not a.no_check_game_day,check_report=not a.no_check_report,fail_on_incomplete=a.fail_on_incomplete,current_version=a.current_version or '')
            except Exception as e:print(f'Chaos pack failed: {e}');return 1
            state_path=Path(a.state) if a.state else Path(a.root)/'.pea_chaos_pack.json'
            try:
                state=load_chaos_state_v2(state_path);plan=plan_chaos_pack(a.root,profile,state)
                if a.write_state:write_chaos_state_v2(a.root,plan,state_path)
            except Exception as e:print(f'Chaos pack failed: {e}');return 1
            report=chaos_pack_report([plan],profile);decision=chaos_pack_gate(report);report['decision']=decision
            if a.emit:Path(a.emit).write_text(json.dumps(report,indent=2,default=str)+'\n',encoding='utf-8')
            print(json.dumps(report,indent=2,default=str))
            if a.check:return 0 if decision['gate']=='PASS' else 1
            return 0

        if c=='capacity-pack':

            from .capacity_pack import (CapacityProfileV2,capacity_pack_capabilities,capacity_pack_gate,capacity_pack_report,plan_capacity_pack,load_capacity_state_v2,write_capacity_state_v2)

            p=argparse.ArgumentParser(prog='pea capacity-pack');p.add_argument('root',nargs='?',default='.');p.add_argument('--capabilities',action='store_true');p.add_argument('--check',action='store_true');p.add_argument('--emit');p.add_argument('--state');p.add_argument('--write-state',action='store_true');p.add_argument('--max-entries',type=int,default=500);p.add_argument('--include-preview',action='store_true');p.add_argument('--no-check-budget',action='store_true');p.add_argument('--no-check-quota',action='store_true');p.add_argument('--no-check-headroom',action='store_true');p.add_argument('--no-check-autoscale',action='store_true');p.add_argument('--no-check-limit',action='store_true');p.add_argument('--no-check-forecast',action='store_true');p.add_argument('--no-check-review',action='store_true');p.add_argument('--fail-on-incomplete',action='store_true');p.add_argument('--current-version');a=p.parse_args(argv[1:])
            if a.capabilities:
                print(json.dumps(capacity_pack_capabilities(),indent=2));return 0
            try:profile=CapacityProfileV2(max_entries=a.max_entries,include_preview=a.include_preview,check_budget=not a.no_check_budget,check_quota=not a.no_check_quota,check_headroom=not a.no_check_headroom,check_autoscale=not a.no_check_autoscale,check_limit=not a.no_check_limit,check_forecast=not a.no_check_forecast,check_review=not a.no_check_review,fail_on_incomplete=a.fail_on_incomplete,current_version=a.current_version or '')
            except Exception as e:print(f'Capacity pack failed: {e}');return 1
            state_path=Path(a.state) if a.state else Path(a.root)/'.pea_capacity_pack.json'
            try:
                state=load_capacity_state_v2(state_path);plan=plan_capacity_pack(a.root,profile,state)
                if a.write_state:write_capacity_state_v2(a.root,plan,state_path)
            except Exception as e:print(f'Capacity pack failed: {e}');return 1
            report=capacity_pack_report([plan],profile);decision=capacity_pack_gate(report);report['decision']=decision
            if a.emit:Path(a.emit).write_text(json.dumps(report,indent=2,default=str)+'\n',encoding='utf-8')
            print(json.dumps(report,indent=2,default=str))
            if a.check:return 0 if decision['gate']=='PASS' else 1
            return 0

        if c=='release-governance':

            from .release_governance import (ReleaseGovernanceProfileV2,release_governance_capabilities,release_governance_gate,release_governance_report,plan_release_governance,load_release_governance_state_v2,write_release_governance_state_v2)

            p=argparse.ArgumentParser(prog='pea release-governance');p.add_argument('root',nargs='?',default='.');p.add_argument('--capabilities',action='store_true');p.add_argument('--check',action='store_true');p.add_argument('--emit');p.add_argument('--state');p.add_argument('--write-state',action='store_true');p.add_argument('--max-entries',type=int,default=500);p.add_argument('--include-preview',action='store_true');p.add_argument('--no-check-change',action='store_true');p.add_argument('--no-check-approval',action='store_true');p.add_argument('--no-check-canary',action='store_true');p.add_argument('--no-check-rollback',action='store_true');p.add_argument('--no-check-flag',action='store_true');p.add_argument('--no-check-audit',action='store_true');p.add_argument('--no-check-checklist',action='store_true');p.add_argument('--fail-on-incomplete',action='store_true');p.add_argument('--current-version');a=p.parse_args(argv[1:])
            if a.capabilities:
                print(json.dumps(release_governance_capabilities(),indent=2));return 0
            try:profile=ReleaseGovernanceProfileV2(max_entries=a.max_entries,include_preview=a.include_preview,check_change=not a.no_check_change,check_approval=not a.no_check_approval,check_canary=not a.no_check_canary,check_rollback=not a.no_check_rollback,check_flag=not a.no_check_flag,check_audit=not a.no_check_audit,check_checklist=not a.no_check_checklist,fail_on_incomplete=a.fail_on_incomplete,current_version=a.current_version or '')
            except Exception as e:print(f'Release governance pack failed: {e}');return 1
            state_path=Path(a.state) if a.state else Path(a.root)/'.pea_release_governance.json'
            try:
                state=load_release_governance_state_v2(state_path);plan=plan_release_governance(a.root,profile,state)
                if a.write_state:write_release_governance_state_v2(a.root,plan,state_path)
            except Exception as e:print(f'Release governance pack failed: {e}');return 1
            report=release_governance_report([plan],profile);decision=release_governance_gate(report);report['decision']=decision
            if a.emit:Path(a.emit).write_text(json.dumps(report,indent=2,default=str)+'\n',encoding='utf-8')
            print(json.dumps(report,indent=2,default=str))
            if a.check:return 0 if decision['gate']=='PASS' else 1
            return 0

        if c=='agent-safety':

            from .agent_safety import (AgentSafetyProfileV2,agent_safety_capabilities,agent_safety_gate,agent_safety_report,plan_agent_safety,load_agent_safety_state_v2,write_agent_safety_state_v2)

            p=argparse.ArgumentParser(prog='pea agent-safety');p.add_argument('root',nargs='?',default='.');p.add_argument('--capabilities',action='store_true');p.add_argument('--check',action='store_true');p.add_argument('--emit');p.add_argument('--state');p.add_argument('--write-state',action='store_true');p.add_argument('--max-entries',type=int,default=500);p.add_argument('--include-preview',action='store_true');p.add_argument('--no-check-tool',action='store_true');p.add_argument('--no-check-dry-run',action='store_true');p.add_argument('--no-check-approval',action='store_true');p.add_argument('--no-check-replay',action='store_true');p.add_argument('--no-check-budget',action='store_true');p.add_argument('--no-check-audit',action='store_true');p.add_argument('--no-check-isolation',action='store_true');p.add_argument('--fail-on-incomplete',action='store_true');p.add_argument('--current-version');a=p.parse_args(argv[1:])
            if a.capabilities:
                print(json.dumps(agent_safety_capabilities(),indent=2));return 0
            try:profile=AgentSafetyProfileV2(max_entries=a.max_entries,include_preview=a.include_preview,check_tool=not a.no_check_tool,check_dry_run=not a.no_check_dry_run,check_approval=not a.no_check_approval,check_replay=not a.no_check_replay,check_budget=not a.no_check_budget,check_audit=not a.no_check_audit,check_isolation=not a.no_check_isolation,fail_on_incomplete=a.fail_on_incomplete,current_version=a.current_version or '')
            except Exception as e:print(f'Agent safety pack failed: {e}');return 1
            state_path=Path(a.state) if a.state else Path(a.root)/'.pea_agent_safety.json'
            try:
                state=load_agent_safety_state_v2(state_path);plan=plan_agent_safety(a.root,profile,state)
                if a.write_state:write_agent_safety_state_v2(a.root,plan,state_path)
            except Exception as e:
                print(f'Agent safety pack failed: {e}');return 1
            report=agent_safety_report([plan],profile);decision=agent_safety_gate(report);report['decision']=decision
            if a.emit:Path(a.emit).write_text(json.dumps(report,indent=2,default=str)+'\n',encoding='utf-8')
            print(json.dumps(report,indent=2,default=str))
            if a.check:return 0 if decision['gate']=='PASS' else 1
            return 0

        if c=='serving-conformance':

            from .serving_conformance import (ServingConformanceProfileV2,serving_conformance_capabilities,serving_conformance_gate,serving_conformance_report,plan_serving_conformance,load_serving_conformance_state_v2,write_serving_conformance_state_v2)

            p=argparse.ArgumentParser(prog='pea serving-conformance');p.add_argument('root',nargs='?',default='.');p.add_argument('--capabilities',action='store_true');p.add_argument('--check',action='store_true');p.add_argument('--emit');p.add_argument('--state');p.add_argument('--write-state',action='store_true');p.add_argument('--max-entries',type=int,default=500);p.add_argument('--include-preview',action='store_true');p.add_argument('--no-check-model',action='store_true');p.add_argument('--no-check-fixture',action='store_true');p.add_argument('--no-check-profile',action='store_true');p.add_argument('--no-check-overload',action='store_true');p.add_argument('--no-check-reload',action='store_true');p.add_argument('--no-check-rollback',action='store_true');p.add_argument('--no-check-report',action='store_true');p.add_argument('--fail-on-incomplete',action='store_true');p.add_argument('--current-version');a=p.parse_args(argv[1:])
            if a.capabilities:
                print(json.dumps(serving_conformance_capabilities(),indent=2));return 0
            try:profile=ServingConformanceProfileV2(max_entries=a.max_entries,include_preview=a.include_preview,check_model=not a.no_check_model,check_fixture=not a.no_check_fixture,check_profile=not a.no_check_profile,check_overload=not a.no_check_overload,check_reload=not a.no_check_reload,check_rollback=not a.no_check_rollback,check_report=not a.no_check_report,fail_on_incomplete=a.fail_on_incomplete,current_version=a.current_version or '')
            except Exception as e:print(f'Serving conformance pack failed: {e}');return 1
            state_path=Path(a.state) if a.state else Path(a.root)/'.pea_serving_conformance.json'
            try:
                state=load_serving_conformance_state_v2(state_path);plan=plan_serving_conformance(a.root,profile,state)
                if a.write_state:write_serving_conformance_state_v2(a.root,plan,state_path)
            except Exception as e:
                print(f'Serving conformance pack failed: {e}');return 1
            report=serving_conformance_report([plan],profile);decision=serving_conformance_gate(report);report['decision']=decision
            if a.emit:Path(a.emit).write_text(json.dumps(report,indent=2,default=str)+'\n',encoding='utf-8')
            print(json.dumps(report,indent=2,default=str))
            if a.check:return 0 if decision['gate']=='PASS' else 1
            return 0

        if c=='pilot-evidence':

            from .pilot_evidence import (PilotEvidenceProfileV2,pilot_evidence_capabilities,pilot_evidence_gate,pilot_evidence_report,plan_pilot_evidence,load_pilot_evidence_state_v2,write_pilot_evidence_state_v2)

            p=argparse.ArgumentParser(prog='pea pilot-evidence');p.add_argument('root',nargs='?',default='.');p.add_argument('--capabilities',action='store_true');p.add_argument('--check',action='store_true');p.add_argument('--emit');p.add_argument('--state');p.add_argument('--write-state',action='store_true');p.add_argument('--max-entries',type=int,default=500);p.add_argument('--include-preview',action='store_true');p.add_argument('--no-check-matrix',action='store_true');p.add_argument('--no-check-ci',action='store_true');p.add_argument('--no-check-coverage',action='store_true');p.add_argument('--no-check-security',action='store_true');p.add_argument('--no-check-pilot',action='store_true');p.add_argument('--no-check-host',action='store_true');p.add_argument('--no-check-baseline',action='store_true');p.add_argument('--fail-on-incomplete',action='store_true');p.add_argument('--current-version');a=p.parse_args(argv[1:])
            if a.capabilities:
                print(json.dumps(pilot_evidence_capabilities(),indent=2));return 0
            try:profile=PilotEvidenceProfileV2(max_entries=a.max_entries,include_preview=a.include_preview,check_matrix=not a.no_check_matrix,check_ci=not a.no_check_ci,check_coverage=not a.no_check_coverage,check_security=not a.no_check_security,check_pilot=not a.no_check_pilot,check_host=not a.no_check_host,check_baseline=not a.no_check_baseline,fail_on_incomplete=a.fail_on_incomplete,current_version=a.current_version or '')
            except Exception as e:print(f'Pilot evidence pack failed: {e}');return 1
            state_path=Path(a.state) if a.state else Path(a.root)/'.pea_pilot_evidence.json'
            try:
                state=load_pilot_evidence_state_v2(state_path);plan=plan_pilot_evidence(a.root,profile,state)
                if a.write_state:write_pilot_evidence_state_v2(a.root,plan,state_path)
            except Exception as e:
                print(f'Pilot evidence pack failed: {e}');return 1
            report=pilot_evidence_report([plan],profile);decision=pilot_evidence_gate(report);report['decision']=decision
            if a.emit:Path(a.emit).write_text(json.dumps(report,indent=2,default=str)+'\n',encoding='utf-8')
            print(json.dumps(report,indent=2,default=str))
            if a.check:return 0 if decision['gate']=='PASS' else 1
            return 0

        if c=='mobile-delivery':

            from .mobile_delivery import (MobileDeliveryProfileV2,mobile_delivery_capabilities,mobile_delivery_gate,mobile_delivery_report,plan_mobile_delivery,load_mobile_delivery_state_v2,write_mobile_delivery_state_v2)

            p=argparse.ArgumentParser(prog='pea mobile-delivery');p.add_argument('root',nargs='?',default='.');p.add_argument('--capabilities',action='store_true');p.add_argument('--check',action='store_true');p.add_argument('--emit');p.add_argument('--state');p.add_argument('--write-state',action='store_true');p.add_argument('--max-entries',type=int,default=500);p.add_argument('--include-preview',action='store_true');p.add_argument('--no-check-android',action='store_true');p.add_argument('--no-check-ios',action='store_true');p.add_argument('--no-check-lifecycle',action='store_true');p.add_argument('--no-check-sdk',action='store_true');p.add_argument('--no-check-sample',action='store_true');p.add_argument('--no-check-pipeline',action='store_true');p.add_argument('--no-check-devices',action='store_true');p.add_argument('--fail-on-incomplete',action='store_true');p.add_argument('--current-version');a=p.parse_args(argv[1:])
            if a.capabilities:
                print(json.dumps(mobile_delivery_capabilities(),indent=2));return 0
            try:profile=MobileDeliveryProfileV2(max_entries=a.max_entries,include_preview=a.include_preview,check_android=not a.no_check_android,check_ios=not a.no_check_ios,check_lifecycle=not a.no_check_lifecycle,check_sdk=not a.no_check_sdk,check_sample=not a.no_check_sample,check_pipeline=not a.no_check_pipeline,check_devices=not a.no_check_devices,fail_on_incomplete=a.fail_on_incomplete,current_version=a.current_version or '')
            except Exception as e:print(f'Mobile delivery pack failed: {e}');return 1
            state_path=Path(a.state) if a.state else Path(a.root)/'.pea_mobile_delivery.json'
            try:
                state=load_mobile_delivery_state_v2(state_path);plan=plan_mobile_delivery(a.root,profile,state)
                if a.write_state:write_mobile_delivery_state_v2(a.root,plan,state_path)
            except Exception as e:
                print(f'Mobile delivery pack failed: {e}');return 1
            report=mobile_delivery_report([plan],profile);decision=mobile_delivery_gate(report);report['decision']=decision
            if a.emit:Path(a.emit).write_text(json.dumps(report,indent=2,default=str)+'\n',encoding='utf-8')
            print(json.dumps(report,indent=2,default=str))
            if a.check:return 0 if decision['gate']=='PASS' else 1
            return 0

        if c=='game-delivery':

            from .game_delivery import (GameDeliveryProfileV2,game_delivery_capabilities,game_delivery_gate,game_delivery_report,plan_game_delivery,load_game_delivery_state_v2,write_game_delivery_state_v2)

            p=argparse.ArgumentParser(prog='pea game-delivery');p.add_argument('root',nargs='?',default='.');p.add_argument('--capabilities',action='store_true');p.add_argument('--check',action='store_true');p.add_argument('--emit');p.add_argument('--state');p.add_argument('--write-state',action='store_true');p.add_argument('--max-entries',type=int,default=500);p.add_argument('--include-preview',action='store_true');p.add_argument('--no-check-runtime',action='store_true');p.add_argument('--no-check-ecs',action='store_true');p.add_argument('--no-check-engine',action='store_true');p.add_argument('--no-check-input',action='store_true');p.add_argument('--no-check-render',action='store_true');p.add_argument('--no-check-hot-reload',action='store_true');p.add_argument('--no-check-build',action='store_true');p.add_argument('--fail-on-incomplete',action='store_true');p.add_argument('--current-version');a=p.parse_args(argv[1:])
            if a.capabilities:
                print(json.dumps(game_delivery_capabilities(),indent=2));return 0
            try:profile=GameDeliveryProfileV2(max_entries=a.max_entries,include_preview=a.include_preview,check_runtime=not a.no_check_runtime,check_ecs=not a.no_check_ecs,check_engine=not a.no_check_engine,check_input=not a.no_check_input,check_render=not a.no_check_render,check_hot_reload=not a.no_check_hot_reload,check_build=not a.no_check_build,fail_on_incomplete=a.fail_on_incomplete,current_version=a.current_version or '')
            except Exception as e:print(f'Game delivery pack failed: {e}');return 1
            state_path=Path(a.state) if a.state else Path(a.root)/'.pea_game_delivery.json'
            try:
                state=load_game_delivery_state_v2(state_path);plan=plan_game_delivery(a.root,profile,state)
                if a.write_state:write_game_delivery_state_v2(a.root,plan,state_path)
            except Exception as e:
                print(f'Game delivery pack failed: {e}');return 1
            report=game_delivery_report([plan],profile);decision=game_delivery_gate(report);report['decision']=decision
            if a.emit:Path(a.emit).write_text(json.dumps(report,indent=2,default=str)+'\n',encoding='utf-8')
            print(json.dumps(report,indent=2,default=str))
            if a.check:return 0 if decision['gate']=='PASS' else 1
            return 0

        if c=='embedded-delivery':

            from .embedded_delivery import (EmbeddedDeliveryProfileV2,embedded_delivery_capabilities,embedded_delivery_gate,embedded_delivery_report,plan_embedded_delivery,load_embedded_delivery_state_v2,write_embedded_delivery_state_v2)

            p=argparse.ArgumentParser(prog='pea embedded-delivery');p.add_argument('root',nargs='?',default='.');p.add_argument('--capabilities',action='store_true');p.add_argument('--check',action='store_true');p.add_argument('--emit');p.add_argument('--state');p.add_argument('--write-state',action='store_true');p.add_argument('--max-entries',type=int,default=500);p.add_argument('--include-preview',action='store_true');p.add_argument('--no-check-nogc',action='store_true');p.add_argument('--no-check-abi',action='store_true');p.add_argument('--no-check-rtos',action='store_true');p.add_argument('--no-check-binary',action='store_true');p.add_argument('--no-check-gpio',action='store_true');p.add_argument('--no-check-update',action='store_true');p.add_argument('--no-check-safety',action='store_true');p.add_argument('--fail-on-incomplete',action='store_true');p.add_argument('--current-version');a=p.parse_args(argv[1:])
            if a.capabilities:
                print(json.dumps(embedded_delivery_capabilities(),indent=2));return 0
            try:profile=EmbeddedDeliveryProfileV2(max_entries=a.max_entries,include_preview=a.include_preview,check_nogc=not a.no_check_nogc,check_abi=not a.no_check_abi,check_rtos=not a.no_check_rtos,check_binary=not a.no_check_binary,check_gpio=not a.no_check_gpio,check_update=not a.no_check_update,check_safety=not a.no_check_safety,fail_on_incomplete=a.fail_on_incomplete,current_version=a.current_version or '')
            except Exception as e:print(f'Embedded delivery pack failed: {e}');return 1
            state_path=Path(a.state) if a.state else Path(a.root)/'.pea_embedded_delivery.json'
            try:
                state=load_embedded_delivery_state_v2(state_path);plan=plan_embedded_delivery(a.root,profile,state)
                if a.write_state:write_embedded_delivery_state_v2(a.root,plan,state_path)
            except Exception as e:
                print(f'Embedded delivery pack failed: {e}');return 1
            report=embedded_delivery_report([plan],profile);decision=embedded_delivery_gate(report);report['decision']=decision
            if a.emit:Path(a.emit).write_text(json.dumps(report,indent=2,default=str)+'\n',encoding='utf-8')
            print(json.dumps(report,indent=2,default=str))
            if a.check:return 0 if decision['gate']=='PASS' else 1
            return 0

        if c=='maturity-gate':

            from .maturity_gate import (MaturityGateProfileV2,maturity_gate_capabilities,maturity_gate_gate,maturity_gate_report,plan_maturity_gate,load_maturity_gate_state_v2,write_maturity_gate_state_v2)

            p=argparse.ArgumentParser(prog='pea maturity-gate');p.add_argument('root',nargs='?',default='.');p.add_argument('--capabilities',action='store_true');p.add_argument('--check',action='store_true');p.add_argument('--emit');p.add_argument('--state');p.add_argument('--write-state',action='store_true');p.add_argument('--max-entries',type=int,default=500);p.add_argument('--include-preview',action='store_true');p.add_argument('--no-check-trust',action='store_true');p.add_argument('--no-check-safety',action='store_true');p.add_argument('--no-check-conformance',action='store_true');p.add_argument('--no-check-sector',action='store_true');p.add_argument('--no-check-pilot',action='store_true');p.add_argument('--no-check-security',action='store_true');p.add_argument('--no-check-freeze',action='store_true');p.add_argument('--fail-on-incomplete',action='store_true');p.add_argument('--current-version');a=p.parse_args(argv[1:])
            if a.capabilities:
                print(json.dumps(maturity_gate_capabilities(),indent=2));return 0
            try:profile=MaturityGateProfileV2(max_entries=a.max_entries,include_preview=a.include_preview,check_trust=not a.no_check_trust,check_safety=not a.no_check_safety,check_conformance=not a.no_check_conformance,check_sector=not a.no_check_sector,check_pilot=not a.no_check_pilot,check_security=not a.no_check_security,check_freeze=not a.no_check_freeze,fail_on_incomplete=a.fail_on_incomplete,current_version=a.current_version or '')
            except Exception as e:print(f'Maturity gate pack failed: {e}');return 1
            state_path=Path(a.state) if a.state else Path(a.root)/'.pea_maturity_gate.json'
            try:
                state=load_maturity_gate_state_v2(state_path);plan=plan_maturity_gate(a.root,profile,state)
                if a.write_state:write_maturity_gate_state_v2(a.root,plan,state_path)
            except Exception as e:
                print(f'Maturity gate pack failed: {e}');return 1
            report=maturity_gate_report([plan],profile);decision=maturity_gate_gate(report);report['decision']=decision
            if a.emit:Path(a.emit).write_text(json.dumps(report,indent=2,default=str)+'\n',encoding='utf-8')
            print(json.dumps(report,indent=2,default=str))
            if a.check:return 0 if decision['gate']=='PASS' else 1
            return 0

        if c=='release-candidate':

            from .release_candidate import (ReleaseCandidateProfileV2,release_candidate_capabilities,release_candidate_gate,release_candidate_report,plan_release_candidate,load_release_candidate_state_v2,write_release_candidate_state_v2)

            p=argparse.ArgumentParser(prog='pea release-candidate');p.add_argument('root',nargs='?',default='.');p.add_argument('--capabilities',action='store_true');p.add_argument('--check',action='store_true');p.add_argument('--emit');p.add_argument('--state');p.add_argument('--write-state',action='store_true');p.add_argument('--max-entries',type=int,default=500);p.add_argument('--include-preview',action='store_true');p.add_argument('--no-check-candidate',action='store_true');p.add_argument('--no-check-dossier',action='store_true');p.add_argument('--no-check-signatures',action='store_true');p.add_argument('--no-check-matrix',action='store_true');p.add_argument('--no-check-upgrade',action='store_true');p.add_argument('--no-check-rollback',action='store_true');p.add_argument('--no-check-approval',action='store_true');p.add_argument('--fail-on-incomplete',action='store_true');p.add_argument('--current-version');a=p.parse_args(argv[1:])
            if a.capabilities:
                print(json.dumps(release_candidate_capabilities(),indent=2));return 0
            try:profile=ReleaseCandidateProfileV2(max_entries=a.max_entries,include_preview=a.include_preview,check_candidate=not a.no_check_candidate,check_dossier=not a.no_check_dossier,check_signatures=not a.no_check_signatures,check_matrix=not a.no_check_matrix,check_upgrade=not a.no_check_upgrade,check_rollback=not a.no_check_rollback,check_approval=not a.no_check_approval,fail_on_incomplete=a.fail_on_incomplete,current_version=a.current_version or '')
            except Exception as e:print(f'Release candidate pack failed: {e}');return 1
            state_path=Path(a.state) if a.state else Path(a.root)/'.pea_release_candidate.json'
            try:
                state=load_release_candidate_state_v2(state_path);plan=plan_release_candidate(a.root,profile,state)
                if a.write_state:write_release_candidate_state_v2(a.root,plan,state_path)
            except Exception as e:
                print(f'Release candidate pack failed: {e}');return 1
            report=release_candidate_report([plan],profile);decision=release_candidate_gate(report);report['decision']=decision
            if a.emit:Path(a.emit).write_text(json.dumps(report,indent=2,default=str)+'\n',encoding='utf-8')
            print(json.dumps(report,indent=2,default=str))
            if a.check:return 0 if decision['gate']=='PASS' else 1
            return 0

        if c=='ci-evidence':

            from .ci_evidence import (CIEvidenceProfileV2,ci_evidence_capabilities,ci_evidence_gate,ci_evidence_report,plan_ci_evidence,load_ci_evidence_state_v2,write_ci_evidence_state_v2)

            p=argparse.ArgumentParser(prog='pea ci-evidence');p.add_argument('root',nargs='?',default='.');p.add_argument('--capabilities',action='store_true');p.add_argument('--check',action='store_true');p.add_argument('--emit');p.add_argument('--state');p.add_argument('--write-state',action='store_true');p.add_argument('--max-entries',type=int,default=500);p.add_argument('--include-preview',action='store_true');p.add_argument('--no-check-run',action='store_true');p.add_argument('--no-check-cells',action='store_true');p.add_argument('--no-check-commit',action='store_true');p.add_argument('--no-check-pytest',action='store_true');p.add_argument('--no-check-scanners',action='store_true');p.add_argument('--no-check-hashes',action='store_true');p.add_argument('--no-check-coverage',action='store_true');p.add_argument('--fail-on-incomplete',action='store_true');p.add_argument('--current-version');a=p.parse_args(argv[1:])
            if a.capabilities:
                print(json.dumps(ci_evidence_capabilities(),indent=2));return 0
            try:profile=CIEvidenceProfileV2(max_entries=a.max_entries,include_preview=a.include_preview,check_run=not a.no_check_run,check_cells=not a.no_check_cells,check_commit=not a.no_check_commit,check_pytest=not a.no_check_pytest,check_scanners=not a.no_check_scanners,check_hashes=not a.no_check_hashes,check_coverage=not a.no_check_coverage,fail_on_incomplete=a.fail_on_incomplete,current_version=a.current_version or '')
            except Exception as e:print(f'CI evidence pack failed: {e}');return 1
            state_path=Path(a.state) if a.state else Path(a.root)/'.pea_ci_evidence.json'
            try:
                state=load_ci_evidence_state_v2(state_path);plan=plan_ci_evidence(a.root,profile,state)
                if a.write_state:write_ci_evidence_state_v2(a.root,plan,state_path)
            except Exception as e:
                print(f'CI evidence pack failed: {e}');return 1
            report=ci_evidence_report([plan],profile);decision=ci_evidence_gate(report);report['decision']=decision
            if a.emit:Path(a.emit).write_text(json.dumps(report,indent=2,default=str)+'\n',encoding='utf-8')
            print(json.dumps(report,indent=2,default=str))
            if a.check:return 0 if decision['gate']=='PASS' else 1
            return 0

        if c=='artifact-attestation':

            from .artifact_attestation import (ArtifactAttestationProfileV2,artifact_attestation_capabilities,artifact_attestation_gate,artifact_attestation_report,plan_artifact_attestation,load_artifact_attestation_state_v2,write_artifact_attestation_state_v2)

            p=argparse.ArgumentParser(prog='pea artifact-attestation');p.add_argument('root',nargs='?',default='.');p.add_argument('--capabilities',action='store_true');p.add_argument('--check',action='store_true');p.add_argument('--emit');p.add_argument('--state');p.add_argument('--write-state',action='store_true');p.add_argument('--max-entries',type=int,default=500);p.add_argument('--include-preview',action='store_true');p.add_argument('--no-check-wheel',action='store_true');p.add_argument('--no-check-sdist',action='store_true');p.add_argument('--no-check-container',action='store_true');p.add_argument('--no-check-sbom',action='store_true');p.add_argument('--no-check-provenance',action='store_true');p.add_argument('--no-check-signature',action='store_true');p.add_argument('--no-check-repro',action='store_true');p.add_argument('--fail-on-incomplete',action='store_true');p.add_argument('--current-version');a=p.parse_args(argv[1:])
            if a.capabilities:
                print(json.dumps(artifact_attestation_capabilities(),indent=2));return 0
            try:profile=ArtifactAttestationProfileV2(max_entries=a.max_entries,include_preview=a.include_preview,check_wheel=not a.no_check_wheel,check_sdist=not a.no_check_sdist,check_container=not a.no_check_container,check_sbom=not a.no_check_sbom,check_provenance=not a.no_check_provenance,check_signature=not a.no_check_signature,check_repro=not a.no_check_repro,fail_on_incomplete=a.fail_on_incomplete,current_version=a.current_version or '')
            except Exception as e:print(f'Artifact attestation pack failed: {e}');return 1
            state_path=Path(a.state) if a.state else Path(a.root)/'.pea_artifact_attestation.json'
            try:
                state=load_artifact_attestation_state_v2(state_path);plan=plan_artifact_attestation(a.root,profile,state)
                if a.write_state:write_artifact_attestation_state_v2(a.root,plan,state_path)
            except Exception as e:
                print(f'Artifact attestation pack failed: {e}');return 1
            report=artifact_attestation_report([plan],profile);decision=artifact_attestation_gate(report);report['decision']=decision
            if a.emit:Path(a.emit).write_text(json.dumps(report,indent=2,default=str)+'\n',encoding='utf-8')
            print(json.dumps(report,indent=2,default=str))
            if a.check:return 0 if decision['gate']=='PASS' else 1
            return 0

        if c=='license-review':

            from .license_review import (LicenseReviewProfileV2,license_review_capabilities,license_review_gate,license_review_report,plan_license_review,load_license_review_state_v2,write_license_review_state_v2)

            p=argparse.ArgumentParser(prog='pea license-review');p.add_argument('root',nargs='?',default='.');p.add_argument('--capabilities',action='store_true');p.add_argument('--check',action='store_true');p.add_argument('--emit');p.add_argument('--state');p.add_argument('--write-state',action='store_true');p.add_argument('--max-entries',type=int,default=500);p.add_argument('--include-preview',action='store_true');p.add_argument('--no-check-inventory',action='store_true');p.add_argument('--no-check-policy',action='store_true');p.add_argument('--no-check-reviewer',action='store_true');p.add_argument('--no-check-approved',action='store_true');p.add_argument('--no-check-unknown',action='store_true');p.add_argument('--no-check-exception',action='store_true');p.add_argument('--no-check-evidence',action='store_true');p.add_argument('--fail-on-incomplete',action='store_true');p.add_argument('--current-version');a=p.parse_args(argv[1:])
            if a.capabilities:
                print(json.dumps(license_review_capabilities(),indent=2));return 0
            try:profile=LicenseReviewProfileV2(max_entries=a.max_entries,include_preview=a.include_preview,check_inventory=not a.no_check_inventory,check_policy=not a.no_check_policy,check_reviewer=not a.no_check_reviewer,check_approved=not a.no_check_approved,check_unknown=not a.no_check_unknown,check_exception=not a.no_check_exception,check_evidence=not a.no_check_evidence,fail_on_incomplete=a.fail_on_incomplete,current_version=a.current_version or '')
            except Exception as e:print(f'License review pack failed: {e}');return 1
            state_path=Path(a.state) if a.state else Path(a.root)/'.pea_license_review.json'
            try:
                state=load_license_review_state_v2(state_path);plan=plan_license_review(a.root,profile,state)
                if a.write_state:write_license_review_state_v2(a.root,plan,state_path)
            except Exception as e:
                print(f'License review pack failed: {e}');return 1
            report=license_review_report([plan],profile);decision=license_review_gate(report);report['decision']=decision
            if a.emit:Path(a.emit).write_text(json.dumps(report,indent=2,default=str)+'\n',encoding='utf-8')
            print(json.dumps(report,indent=2,default=str))
            if a.check:return 0 if decision['gate']=='PASS' else 1
            return 0

        if c=='live-integration':

            from .live_integration import (LiveIntegrationProfileV2,live_integration_capabilities,live_integration_gate,live_integration_report,plan_live_integration,load_live_integration_state_v2,write_live_integration_state_v2)

            p=argparse.ArgumentParser(prog='pea live-integration');p.add_argument('root',nargs='?',default='.');p.add_argument('--capabilities',action='store_true');p.add_argument('--check',action='store_true');p.add_argument('--emit');p.add_argument('--state');p.add_argument('--write-state',action='store_true');p.add_argument('--max-entries',type=int,default=500);p.add_argument('--include-preview',action='store_true');p.add_argument('--no-check-database',action='store_true');p.add_argument('--no-check-cloud',action='store_true');p.add_argument('--no-check-sharepoint',action='store_true');p.add_argument('--no-check-sftp',action='store_true');p.add_argument('--no-check-redis',action='store_true');p.add_argument('--no-check-redaction',action='store_true');p.add_argument('--no-check-fixture',action='store_true');p.add_argument('--fail-on-incomplete',action='store_true');p.add_argument('--current-version');a=p.parse_args(argv[1:])
            if a.capabilities:
                print(json.dumps(live_integration_capabilities(),indent=2));return 0
            try:profile=LiveIntegrationProfileV2(max_entries=a.max_entries,include_preview=a.include_preview,check_database=not a.no_check_database,check_cloud=not a.no_check_cloud,check_sharepoint=not a.no_check_sharepoint,check_sftp=not a.no_check_sftp,check_redis=not a.no_check_redis,check_redaction=not a.no_check_redaction,check_fixture=not a.no_check_fixture,fail_on_incomplete=a.fail_on_incomplete,current_version=a.current_version or '')
            except Exception as e:print(f'Live integration pack failed: {e}');return 1
            state_path=Path(a.state) if a.state else Path(a.root)/'.pea_live_integration.json'
            try:
                state=load_live_integration_state_v2(state_path);plan=plan_live_integration(a.root,profile,state)
                if a.write_state:write_live_integration_state_v2(a.root,plan,state_path)
            except Exception as e:
                print(f'Live integration pack failed: {e}');return 1
            report=live_integration_report([plan],profile);decision=live_integration_gate(report);report['decision']=decision
            if a.emit:Path(a.emit).write_text(json.dumps(report,indent=2,default=str)+'\n',encoding='utf-8')
            print(json.dumps(report,indent=2,default=str))
            if a.check:return 0 if decision['gate']=='PASS' else 1
            return 0

        if c=='security-soak':

            from .security_soak import (SecuritySoakProfileV2,security_soak_capabilities,security_soak_gate,security_soak_report,plan_security_soak,load_security_soak_state_v2,write_security_soak_state_v2)

            p=argparse.ArgumentParser(prog='pea security-soak');p.add_argument('root',nargs='?',default='.');p.add_argument('--capabilities',action='store_true');p.add_argument('--check',action='store_true');p.add_argument('--emit');p.add_argument('--state');p.add_argument('--write-state',action='store_true');p.add_argument('--max-entries',type=int,default=500);p.add_argument('--include-preview',action='store_true');p.add_argument('--no-check-review',action='store_true');p.add_argument('--no-check-threat',action='store_true');p.add_argument('--no-check-fuzz',action='store_true');p.add_argument('--no-check-remediation',action='store_true');p.add_argument('--no-check-soak',action='store_true');p.add_argument('--no-check-load',action='store_true');p.add_argument('--no-check-slo',action='store_true');p.add_argument('--fail-on-incomplete',action='store_true');p.add_argument('--current-version');a=p.parse_args(argv[1:])
            if a.capabilities:
                print(json.dumps(security_soak_capabilities(),indent=2));return 0
            try:profile=SecuritySoakProfileV2(max_entries=a.max_entries,include_preview=a.include_preview,check_review=not a.no_check_review,check_threat=not a.no_check_threat,check_fuzz=not a.no_check_fuzz,check_remediation=not a.no_check_remediation,check_soak=not a.no_check_soak,check_load=not a.no_check_load,check_slo=not a.no_check_slo,fail_on_incomplete=a.fail_on_incomplete,current_version=a.current_version or '')
            except Exception as e:print(f'Security and soak pack failed: {e}');return 1
            state_path=Path(a.state) if a.state else Path(a.root)/'.pea_security_soak.json'
            try:
                state=load_security_soak_state_v2(state_path);plan=plan_security_soak(a.root,profile,state)
                if a.write_state:write_security_soak_state_v2(a.root,plan,state_path)
            except Exception as e:
                print(f'Security and soak pack failed: {e}');return 1
            report=security_soak_report([plan],profile);decision=security_soak_gate(report);report['decision']=decision
            if a.emit:Path(a.emit).write_text(json.dumps(report,indent=2,default=str)+'\n',encoding='utf-8')
            print(json.dumps(report,indent=2,default=str))
            if a.check:return 0 if decision['gate']=='PASS' else 1
            return 0

        if c=='support-operations':

            from .support_operations import (SupportOperationsProfileV2,support_operations_capabilities,support_operations_gate,support_operations_report,plan_support_operations,load_support_operations_state_v2,write_support_operations_state_v2)

            p=argparse.ArgumentParser(prog='pea support-operations');p.add_argument('root',nargs='?',default='.');p.add_argument('--capabilities',action='store_true');p.add_argument('--check',action='store_true');p.add_argument('--emit');p.add_argument('--state');p.add_argument('--write-state',action='store_true');p.add_argument('--max-entries',type=int,default=500);p.add_argument('--include-preview',action='store_true');p.add_argument('--no-check-policy',action='store_true');p.add_argument('--no-check-incident',action='store_true');p.add_argument('--no-check-rollback',action='store_true');p.add_argument('--no-check-owner',action='store_true');p.add_argument('--no-check-drill',action='store_true');p.add_argument('--no-check-sla',action='store_true');p.add_argument('--no-check-escalation',action='store_true');p.add_argument('--fail-on-incomplete',action='store_true');p.add_argument('--current-version');a=p.parse_args(argv[1:])
            if a.capabilities:
                print(json.dumps(support_operations_capabilities(),indent=2));return 0
            try:profile=SupportOperationsProfileV2(max_entries=a.max_entries,include_preview=a.include_preview,check_policy=not a.no_check_policy,check_incident=not a.no_check_incident,check_rollback=not a.no_check_rollback,check_owner=not a.no_check_owner,check_drill=not a.no_check_drill,check_sla=not a.no_check_sla,check_escalation=not a.no_check_escalation,fail_on_incomplete=a.fail_on_incomplete,current_version=a.current_version or '')
            except Exception as e:print(f'Support operations pack failed: {e}');return 1
            state_path=Path(a.state) if a.state else Path(a.root)/'.pea_support_operations.json'
            try:
                state=load_support_operations_state_v2(state_path);plan=plan_support_operations(a.root,profile,state)
                if a.write_state:write_support_operations_state_v2(a.root,plan,state_path)
            except Exception as e:
                print(f'Support operations pack failed: {e}');return 1
            report=support_operations_report([plan],profile);decision=support_operations_gate(report);report['decision']=decision
            if a.emit:Path(a.emit).write_text(json.dumps(report,indent=2,default=str)+'\n',encoding='utf-8')
            print(json.dumps(report,indent=2,default=str))
            if a.check:return 0 if decision['gate']=='PASS' else 1
            return 0

        if c=='stable-declaration':

            from .stable_declaration import (StableDeclarationProfileV2,stable_declaration_capabilities,stable_declaration_gate,stable_declaration_report,plan_stable_declaration,load_stable_declaration_state_v2,write_stable_declaration_state_v2)

            p=argparse.ArgumentParser(prog='pea stable-declaration');p.add_argument('root',nargs='?',default='.');p.add_argument('--capabilities',action='store_true');p.add_argument('--check',action='store_true');p.add_argument('--emit');p.add_argument('--state');p.add_argument('--write-state',action='store_true');p.add_argument('--max-entries',type=int,default=500);p.add_argument('--include-preview',action='store_true');p.add_argument('--no-check-final',action='store_true');p.add_argument('--no-check-pre-v1',action='store_true');p.add_argument('--no-check-maturity',action='store_true');p.add_argument('--no-check-candidate',action='store_true');p.add_argument('--no-check-attestation',action='store_true');p.add_argument('--no-check-approval',action='store_true');p.add_argument('--no-check-declaration',action='store_true');p.add_argument('--fail-on-incomplete',action='store_true');p.add_argument('--current-version');a=p.parse_args(argv[1:])
            if a.capabilities:
                print(json.dumps(stable_declaration_capabilities(),indent=2));return 0
            try:profile=StableDeclarationProfileV2(max_entries=a.max_entries,include_preview=a.include_preview,check_final=not a.no_check_final,check_pre_v1=not a.no_check_pre_v1,check_maturity=not a.no_check_maturity,check_candidate=not a.no_check_candidate,check_attestation=not a.no_check_attestation,check_approval=not a.no_check_approval,check_declaration=not a.no_check_declaration,fail_on_incomplete=a.fail_on_incomplete,current_version=a.current_version or '')
            except Exception as e:print(f'Stable declaration pack failed: {e}');return 1
            state_path=Path(a.state) if a.state else Path(a.root)/'.pea_stable_declaration.json'
            try:
                state=load_stable_declaration_state_v2(state_path);plan=plan_stable_declaration(a.root,profile,state)
                if a.write_state:write_stable_declaration_state_v2(a.root,plan,state_path)
            except Exception as e:
                print(f'Stable declaration pack failed: {e}');return 1
            report=stable_declaration_report([plan],profile);decision=stable_declaration_gate(report);report['decision']=decision
            if a.emit:Path(a.emit).write_text(json.dumps(report,indent=2,default=str)+'\n',encoding='utf-8')
            print(json.dumps(report,indent=2,default=str))
            if a.check:return 0 if decision['gate']=='PASS' else 1
            return 0

        if c in ('check','lint'):

            p=argparse.ArgumentParser(prog=f'pea {c}');p.add_argument('paths',nargs='+');p.add_argument('--json',action='store_true');a=p.parse_args(argv[1:]);errors=warnings=0;items=[]

            for f in discover_pea(a.paths):

                for d in check_source(f.read_text(encoding='utf-8'),str(f)):
                    if a.json: items.append({'file':str(f),'severity':d.severity,'message':getattr(d,'message',str(d)),'line':getattr(d,'line',None),'column':getattr(d,'col',getattr(d,'column',None))})
                    else: print(d.render(str(f)))
                    errors+=d.severity=='error';warnings+=d.severity!='error'

            if a.json: print(json.dumps({'ok':errors==0,'errors':errors,'warnings':warnings,'items':items},indent=2))
            elif c=='lint':print(f'Lint: {errors} error(s), {warnings} warning(s)')

            return 1 if errors else 0

        if c=='wasm-build':

            from .compiler import compile_source_to_bytecode

            from .wasm import compile_peac_to_wasm

            ip=Path(argv[1]);op=Path(argv[2] if len(argv)>2 else ip.with_suffix('.wasm'));compile_peac_to_wasm(compile_source_to_bytecode(ip.read_text(encoding='utf-8'),str(ip))).save(op);print(op);return 0

        if c=='wasm-inspect':

            from .wasm import inspect_wasm

            print(json.dumps(inspect_wasm(argv[1])['manifest'],indent=2));return 0

        

        if c=='docs':

            p=argparse.ArgumentParser(prog='pea docs');p.add_argument('path');p.add_argument('-o','--output');a=p.parse_args(argv[1:]);doc=generate_docs(Path(a.path).read_text(encoding='utf-8'),a.path)

            if a.output:Path(a.output).write_text(doc,encoding='utf-8');print(a.output)

            else:print(doc,end='')

            return 0

        if c=='registry':

            from .registry_server import serve

            sub=argv[1] if len(argv)>1 else None

            if sub=='serve':

                host='127.0.0.1';port=8788;storage='./registry-storage';name='pealang'

                private_key_path=None;public_key_path=None;trust_store_path=None

                i=2

                while i+1<len(argv):

                    if argv[i]=='--host':host=argv[i+1];i+=2;continue

                    if argv[i]=='--port':port=int(argv[i+1]);i+=2;continue

                    if argv[i]=='--storage':storage=argv[i+1];i+=2;continue

                    if argv[i]=='--name':name=argv[i+1];i+=2;continue

                    if argv[i]=='--private-key':private_key_path=argv[i+1];i+=2;continue

                    if argv[i]=='--public-key':public_key_path=argv[i+1];i+=2;continue

                    if argv[i]=='--trust-store':trust_store_path=argv[i+1];i+=2;continue

                    i+=1

                serve(host=host,port=port,storage_dir=storage,registry_name=name,

                      private_key_path=private_key_path,

                      public_key_path=public_key_path,

                      trust_store_path=trust_store_path)

                return 0

            if sub=='keys':

                from .ed25519_signing import PublicTrustStore,default_trust_store_path,generate_ed25519_keypair

                action=argv[2] if len(argv)>2 else None

                rest=argv[3:]

                trust_store=default_trust_store_path()

                label=None;reason=None;registry_name=None;public_key_path=None

                positional=[]

                i=0

                while i<len(rest):

                    if rest[i] in ('--trust-store','--label','--reason','--name','--public-key') and i+1<len(rest):

                        flag=rest[i];value=rest[i+1]

                        if flag=='--trust-store':trust_store=value

                        elif flag=='--label':label=value

                        elif flag=='--reason':reason=value

                        elif flag=='--name':registry_name=value

                        else:public_key_path=value

                        i+=2;continue

                    positional.append(rest[i]);i+=1

                if action=='generate':

                    if not positional:

                        print('Usage: pea registry keys generate <private.key> [--public-key PATH] [--trust-store PATH]');return 1

                    key_id,private_path,pub_path=generate_ed25519_keypair(positional[0],public_key_path)

                    print(json.dumps({'ok':True,'key_id':key_id,'private_key':str(private_path),'public_key':str(pub_path)},indent=2));return 0

                store=PublicTrustStore(trust_store)

                if action=='list':

                    print(json.dumps(store.data,indent=2,sort_keys=True));return 0

                if action=='trust':

                    if not positional:

                        print('Usage: pea registry keys trust <public.key> [--label LABEL] [--trust-store PATH]');return 1

                    key_id=store.trust(positional[0],label=label)

                    print(json.dumps({'ok':True,'key_id':key_id,'trust_store':str(store.path)},indent=2));return 0

                if action=='revoke':

                    if not positional:

                        print('Usage: pea registry keys revoke <key-id> [--reason REASON] [--trust-store PATH]');return 1

                    store.revoke(positional[0],reason or 'revoked')

                    print(json.dumps({'ok':True,'key_id':positional[0],'revoked':True},indent=2));return 0

                if action=='configure':

                    if len(positional)<2:

                        print('Usage: pea registry keys configure <registry-url> <key-id>... [--name NAME] [--trust-store PATH]');return 1

                    url=positional[0];key_ids=positional[1:]

                    store.configure_registry(registry_name or url,url,key_ids)

                    print(json.dumps({'ok':True,'registry':registry_name or url,'url':url,'keys':key_ids},indent=2));return 0

                if action=='rotate':

                    if len(positional)<2:

                        print('Usage: pea registry keys rotate <old-key-id> <new-public.key> [--label LABEL] [--reason REASON] [--trust-store PATH]');return 1

                    new_key_id=store.rotate(positional[0],positional[1],label=label,reason=reason or 'rotated')

                    print(json.dumps({'ok':True,'old_key_id':positional[0],'new_key_id':new_key_id},indent=2));return 0

                print('Usage: pea registry keys generate|list|trust|revoke|configure|rotate ...');return 1

            if sub=='resolve':

                from .package_manager import DEFAULT_REGISTRY,fetch_registry_versions,select_registry_version

                name=argv[2] if len(argv)>2 else None
                constraint=argv[3] if len(argv)>3 else '*'
                registry=DEFAULT_REGISTRY;token=None;offline=False;as_json=False

                i=4
                while i<len(argv):
                    if argv[i]=='--registry' and i+1<len(argv):registry=argv[i+1];i+=2;continue
                    if argv[i]=='--token' and i+1<len(argv):token=argv[i+1];i+=2;continue
                    if argv[i]=='--offline':offline=True;i+=1;continue
                    if argv[i]=='--json':as_json=True;i+=1;continue
                    i+=1

                if not name:
                    print('Usage: pea registry resolve <name> [constraint] [--registry URL] [--token TOKEN] [--offline] [--json]');return 1

                info=fetch_registry_versions(name,registry,token=token,offline=offline)
                selected=select_registry_version(info['versions'],constraint)
                report={'name':name,'constraint':constraint,'registry':registry,'selected':selected,'versions':info['versions'],'cached':info['cached'],'offline':offline}
                if as_json:print(json.dumps(report,indent=2))
                else:print(f"{name} {selected['version']} from {registry} sha256={selected.get('sha256','')}")
                return 0

            if sub=='namespace':

                from .registry_server import RegistryServer

                action=argv[2] if len(argv)>2 else None

                storage='./registry-storage'

                positional=[]

                i=3

                while i<len(argv):

                    if argv[i]=='--storage' and i+1<len(argv):storage=argv[i+1];i+=2;continue

                    positional.append(argv[i]);i+=1

                srv=RegistryServer(storage)

                if action in ('create','allow'):

                    if len(positional)<2:

                        print(f'Usage: pea registry namespace {action} <namespace> <principal> [--storage DIR]');return 1

                    namespace,principal=positional[0],positional[1]

                    srv.authorize_namespace(namespace,principal)

                    print(json.dumps({'ok':True,'namespace':namespace,'principal':principal},indent=2));return 0

                if action=='list':

                    print(json.dumps(srv.namespace_list(),indent=2,sort_keys=True));return 0

                print('Usage: pea registry namespace create|allow|list ...');return 1

            if sub=='register-publisher':

                token=argv[2] if len(argv)>2 else None

                publisher=argv[3] if len(argv)>3 else None

                if not token or not publisher:

                    print('Usage: pea registry register-publisher <token> <publisher-id> [--storage DIR]');return 1

                from .registry_server import RegistryServer

                storage='./registry-storage'

                i=4

                while i+1<len(argv):

                    if argv[i]=='--storage':storage=argv[i+1];i+=2;continue

                    i+=1

                srv=RegistryServer(storage)

                srv.register_publisher(token,publisher)

                print(f'Registered publisher {publisher}')

                return 0

            print('Usage: pea registry serve|resolve|register-publisher|keys|namespace ...');return 1

        if c=='ext':

            from .extension_registry import ExtensionRegistry

            sub=argv[1] if len(argv)>1 else None

            if sub=='list':

                from .interpreter import Interpreter

                interp=Interpreter()

                ns=interp.extension_registry.list_all()

                print('Extension functions:')

                for name in ns['functions']:

                    print(f'  {name}')

                print('Extension types:')

                for name in ns['types']:

                    print(f'  {name}')

                print('Extension operators:')

                for name in ns['operators']:

                    print(f'  {name}')

                print('Extension namespaces:')

                for name in ns['namespaces']:

                    print(f'  {name}')

                print('Loaded modules:')

                for name in ns['loaded_modules']:

                    print(f'  {name}')

                return 0

            if sub=='load':

                mod_name=argv[2] if len(argv)>2 else None

                if not mod_name:

                    print('Usage: pea ext load <module_name>');return 1

                from .interpreter import Interpreter

                interp=Interpreter()

                try:

                    mod=__import__(mod_name)

                    interp.extension_registry.register_module(mod_name,mod)

                    # Register functions in global env

                    for name,fn in interp.extension_registry.functions.items():

                        if fn.func is not None:

                            interp.global_env.define(name,fn.func,True)

                    print(f'Loaded extension module: {mod_name}')

                except ImportError as e:

                    print(f'Failed to load extension module: {e}');return 1

                return 0

            if sub=='info':

                name=argv[2] if len(argv)>2 else None

                if not name:

                    print('Usage: pea ext info <name>');return 1

                from .interpreter import Interpreter

                interp=Interpreter()

                ext_func=interp.extension_registry.get_function(name)

                ext_type=interp.extension_registry.get_type(name)

                ext_op=interp.extension_registry.get_operator(name)

                ext_ns=interp.extension_registry.get_namespace(name)

                if ext_func:

                    print(f'Function: {ext_func.name}')

                    print(f'  Arg count: {ext_func.arg_count}')

                    print(f'  Doc: {ext_func.doc}')

                elif ext_type:

                    print(f'Type: {ext_type.name}')

                    print(f'  Methods: {", ".join(ext_type.methods.keys())}')

                    print(f'  Doc: {ext_type.doc}')

                elif ext_op:

                    print(f'Operator: {ext_op.symbol}')

                    print(f'  Precedence: {ext_op.precedence}')

                    print(f'  Doc: {ext_op.doc}')

                elif ext_ns:

                    print(f'Namespace: {ext_ns.name}')

                    print(f'  Symbols: {", ".join(ext_ns.symbols.keys())}')

                else:

                    print(f'Extension not found: {name}');return 1

                return 0

            if sub=='type':

                from .interpreter import Interpreter

                name=argv[2] if len(argv)>2 else None

                if not name:

                    print('Usage: pea ext type <name>');return 1

                interp=Interpreter()

                ts=interp.extension_type_system

                if ts is None:

                    print(f'Extension type system not available');return 1

                if ts.has_type(name):

                    type_ref=ts.get_type_ref(name)

                    methods=ts.list_types()

                    if name in methods:

                        ext_type=interp.extension_registry.get_type(name)

                        print(f'Type: {name}')

                        print(f'  Methods: {", ".join(sorted(ext_type.methods.keys()))}')

                        print(f'  Doc: {ext_type.doc}')

                    else:

                        print(f'Type: {name}')

                        print(f'  No extension type registered')

                else:

                    print(f'Extension type not found: {name}');return 1

                return 0

            if sub=='deprecate':

                from .extension_lifecycle import ExtensionLifecycleManager

                name=argv[2] if len(argv)>2 else None
                version=argv[3] if len(argv)>3 else None

                if not name or not version:

                    print('Usage: pea ext deprecate <name> <version> [--message <msg>] [--replacement <name>] [--migration-guide <path>] [--removal-version <ver>] [--removal-date <date>]');return 1

                # Parse optional args
                message=""
                replacement=None
                migration_guide=None
                removal_version=None
                removal_date=None

                i=4
                while i+1<len(argv):

                    if argv[i]=='--message':message=argv[i+1];i+=2;continue

                    if argv[i]=='--replacement':replacement=argv[i+1];i+=2;continue

                    if argv[i]=='--migration-guide':migration_guide=argv[i+1];i+=2;continue

                    if argv[i]=='--removal-version':removal_version=argv[i+1];i+=2;continue

                    if argv[i]=='--removal-date':removal_date=int(argv[i+1]);i+=2;continue

                    i+=1

                lm=ExtensionLifecycleManager()

                dep=lm.deprecate(name, version, message=message, replacement=replacement, migration_guide=migration_guide, removal_version=removal_version, removal_date=removal_date)

                print(f'Deprecated {name}@{version}')

                if dep.message:

                    print(f'  Message: {dep.message}')

                if dep.replacement:

                    print(f'  Replacement: {dep.replacement}')

                if dep.migration_guide:

                    print(f'  Migration guide: {dep.migration_guide}')

                if dep.removal_version:

                    print(f'  Removal version: {dep.removal_version}')

                return 0

            if sub=='lifecycle':

                from .extension_lifecycle import ExtensionLifecycleManager

                name=argv[2] if len(argv)>2 else None

                if not name:

                    print('Usage: pea ext lifecycle <name>');return 1

                lm=ExtensionLifecycleManager()

                deps=[d for d in lm.list_deprecated() if d.name==name]

                print(f'Extension: {name}')

                versions=lm.versions.get(name,[])

                if versions:

                    print(f'  Versions: {", ".join(v.version for v in versions)}')

                if deps:

                    print('  Deprecated versions:')

                    for d in deps:

                        print(f'    {d.deprecated_version} - {d.message or "(no message)"}')

                        if d.replacement:

                            print(f'      Replacement: {d.replacement}')

                        if d.migration_guide:

                            print(f'      Migration guide: {d.migration_guide}')

                        if d.removal_version:

                            print(f'      Removal version: {d.removal_version}')

                else:

                    print('  No deprecated versions')

                return 0

            if sub=='migrate':

                from .extension_lifecycle import ExtensionLifecycleManager

                name=argv[2] if len(argv)>2 else None

                from_version=argv[3] if len(argv)>3 else None

                to_version=argv[4] if len(argv)>4 else None

                if not name or not from_version or not to_version:

                    print('Usage: pea ext migrate <name> <from_version> <to_version>');return 1

                lm=ExtensionLifecycleManager()

                result=lm.check_compatibility(name, from_version, to_version)

                print(f'Compatibility: {name} {from_version} -> {to_version}')

                print(f'  Compatible: {result["compatible"]}')

                if result.get('from_deprecated'):

                    print(f'  Warning: {from_version} is deprecated')

                if result.get('to_deprecated'):

                    print(f'  Warning: {to_version} is deprecated')

                if result.get('major_changed'):

                    print(f'  Warning: Major version change detected')

                if result.get('migration_guide'):

                    print(f'  Migration guide: {result["migration_guide"]}')

                if result.get('replacement'):

                    print(f'  Replacement: {result["replacement"]}')

                return 0

            print('Usage: pea ext list|load <module>|info <name>|deprecate <name> <version>|lifecycle <name>|migrate <name> <from> <to>');return 1

        if c=='lib':

            from .package_manager import build_library, sign_library, quality_check, inspect_library, verify_library_provenance, reproducible_build_check
            import urllib.request, urllib.error, json as _json

            sub=argv[1] if len(argv)>1 else None

            if sub=='new':
                p=argparse.ArgumentParser(prog='pea lib new')
                p.add_argument('name')
                p.add_argument('--template',default='library')
                a=p.parse_args(argv[2:])
                out=init_project(a.name,a.name,a.template,{})
                print(out);return 0

            if sub=='build':
                p=argparse.ArgumentParser(prog='pea lib build')
                p.add_argument('path',nargs='?',default='.')
                p.add_argument('-o','--output')
                a=p.parse_args(argv[2:])
                out,h=build_library(a.path,a.output)
                print(f'{out}\nsha256 {h}');return 0

            if sub=='quality':
                path=argv[2] if len(argv)>2 else '.'
                result=quality_check(path)
                print(json.dumps(result,indent=2));return 0 if result['ok'] else 1

            if sub=='inspect':
                path=None
                as_json=False
                i=2
                while i<len(argv):
                    arg=argv[i]
                    if arg=='--json':as_json=True;i+=1;continue
                    if path is None:path=arg
                    i+=1
                if not path:
                    print('Usage: pea lib inspect <package.pelib> [--json]');return 1
                info=inspect_library(path)
                if as_json:
                    print(json.dumps(info,indent=2))
                else:
                    print(f"Package: {info['name']} {info['version']}")
                    print(f"Format: {info['format']}")
                    print(f"Exports: {', '.join(info['exports']) or '(none)'}")
                    print(f"Files: {len(info['files'])}")
                    print(f"SHA-256: {info['sha256']}")
                    if info.get('provenance'):
                        print(f"Provenance: {info['provenance'].get('format','')} deterministic={bool(info['provenance'].get('deterministic'))}")
                return 0

            if sub=='reproducible':
                p=argparse.ArgumentParser(prog='pea lib reproducible')
                p.add_argument('path',nargs='?',default='.')
                p.add_argument('--runs',type=int,default=2)
                a=p.parse_args(argv[2:])
                result=reproducible_build_check(a.path,runs=a.runs)
                print(json.dumps(result,indent=2));return 0 if result['ok'] else 1

            if sub=='provenance':
                path=None
                as_json=False
                i=2
                while i<len(argv):
                    arg=argv[i]
                    if arg=='--json':as_json=True;i+=1;continue
                    if path is None:path=arg
                    i+=1
                if not path:
                    print('Usage: pea lib provenance <package.pelib> [--json]');return 1
                result=verify_library_provenance(path)
                if as_json:
                    print(json.dumps(result,indent=2))
                else:
                    print(f"Package: {result['package']} sha256={result['sha256']}")
                    print(f"Deterministic: {bool(result['provenance'] and result['provenance'].get('deterministic'))}")
                    print(f"Builder: {(result['provenance'] or {}).get('builder','')} {(result['provenance'] or {}).get('builder_version','')}")
                    for issue in result['issues']:print(f"Issue: {issue}")
                return 0 if result['ok'] else 1

            if sub=='publish':
                path=None
                registry='http://127.0.0.1:8788'
                token=None
                dry_run=False
                sign=False
                private_key=None
                publisher=None
                trust_store=None
                namespace=None
                private=False
                allowed=[]
                i=2
                while i<len(argv):
                    arg=argv[i]
                    if arg=='--registry' and i+1<len(argv):registry=argv[i+1];i+=2;continue
                    if arg=='--token' and i+1<len(argv):token=argv[i+1];i+=2;continue
                    if arg=='--private-key' and i+1<len(argv):private_key=argv[i+1];i+=2;continue
                    if arg=='--publisher' and i+1<len(argv):publisher=argv[i+1];i+=2;continue
                    if arg=='--trust-store' and i+1<len(argv):trust_store=argv[i+1];i+=2;continue
                    if arg=='--namespace' and i+1<len(argv):namespace=argv[i+1];i+=2;continue
                    if arg=='--allow' and i+1<len(argv):allowed.append(argv[i+1]);i+=2;continue
                    if arg=='--private':private=True;i+=1;continue
                    if arg=='--dry-run':dry_run=True;i+=1;continue
                    if arg=='--sign':sign=True;i+=1;continue
                    if path is None:path=arg
                    i+=1
                if not path:
                    print('Usage: pea lib publish <path> [--registry URL] [--token TOKEN] [--dry-run] [--sign --private-key PATH] [--namespace NS] [--private] [--allow PRINCIPAL]');return 1
                root=Path(path).resolve()
                mf,data=load_pea_toml(root)
                name=data['project']['name'];version=data['project']['version']
                signed=None
                if sign:
                    signed=sign_library(root,private_key=private_key,publisher=publisher,trust_store=trust_store)
                    out,h=signed['path'],signed['sha256']
                else:
                    out,h=build_library(root)
                if dry_run:
                    if signed:
                        print(f"Dry-run: built library at {out} sha256={h} signed_by={signed['key_id']} signature={signed['signature']}")
                    else:
                        print(f'Dry-run: built library at {out} sha256={h}')
                    return 0
                package_bytes=Path(out).read_bytes()
                if not token:
                    token_file=Path.home()/'.pealang'/'registry_tokens.json'
                    if token_file.exists():
                        try:
                            tokens=_json.loads(token_file.read_text())
                            token=tokens.get(registry)
                        except Exception:
                            token=None
                if not token:
                    print('Error: No registry token. Use --token or pea login first.');return 1
                url=f'{registry}/api/v1/packages/{name}/{version}'
                req=urllib.request.Request(url,data=package_bytes,method='PUT')
                req.add_header('Authorization','Bearer '+token)
                req.add_header('Content-Type','application/octet-stream')
                if signed:
                    req.add_header('X-PeaLang-Signature',base64.b64encode(Path(signed['signature']).read_bytes()).decode('ascii'))
                if namespace:req.add_header('X-PeaLang-Namespace',namespace)
                if private:req.add_header('X-PeaLang-Visibility','private')
                if allowed:req.add_header('X-PeaLang-Allow',','.join(allowed))
                try:
                    with urllib.request.urlopen(req) as resp:
                        if resp.status==201:
                            result=_json.loads(resp.read().decode())
                            print(f'Published {result["name"]} {result["version"]} (sha256={result["sha256"]})')
                        else:
                            print(f'Upload failed: HTTP {resp.status}');return 1
                except urllib.error.HTTPError as e:
                    body=e.read().decode() if e.fp else ''
                    print(f'Upload failed: HTTP {e.code} {body}');return 1
                except Exception as e:
                    print(f'Upload failed: {e}');return 1
                return 0

            print('Usage: pea lib new <name> | pea lib build <path> [-o output] | pea lib quality <path> | pea lib publish <path> [--registry URL] [--token TOKEN] [--sign --private-key PATH]');return 1

        if c=='publish':

            from .package_manager import build_library, sign_library
            import urllib.request, urllib.error, json as _json

            path=None
            registry='http://127.0.0.1:8788'
            token=None
            dry_run=False
            sign=False
            private_key=None
            publisher=None
            trust_store=None
            namespace=None
            private=False
            allowed=[]

            i=1
            while i<len(argv):
                arg=argv[i]
                if arg=='--registry' and i+1<len(argv):registry=argv[i+1];i+=2;continue
                if arg=='--token' and i+1<len(argv):token=argv[i+1];i+=2;continue
                if arg=='--private-key' and i+1<len(argv):private_key=argv[i+1];i+=2;continue
                if arg=='--publisher' and i+1<len(argv):publisher=argv[i+1];i+=2;continue
                if arg=='--trust-store' and i+1<len(argv):trust_store=argv[i+1];i+=2;continue
                if arg=='--namespace' and i+1<len(argv):namespace=argv[i+1];i+=2;continue
                if arg=='--allow' and i+1<len(argv):allowed.append(argv[i+1]);i+=2;continue
                if arg=='--private':private=True;i+=1;continue
                if arg=='--dry-run':dry_run=True;i+=1;continue
                if arg=='--sign':sign=True;i+=1;continue
                if path is None:path=arg
                i+=1

            if not path:
                print('Usage: pea publish <path> [--registry URL] [--token TOKEN] [--dry-run] [--sign --private-key PATH] [--namespace NS] [--private] [--allow PRINCIPAL]');return 1

            root=Path(path).resolve()
            mf,data=load_pea_toml(root)
            name=data['project']['name'];version=data['project']['version']

            # Build and optionally sign the library package
            signed=None
            if sign:
                signed=sign_library(root,private_key=private_key,publisher=publisher,trust_store=trust_store)
                out,h=signed['path'],signed['sha256']
            else:
                out,h=build_library(root)
            package_bytes=Path(out).read_bytes()
            if dry_run:
                if signed:
                    print(f"Dry-run: built library at {out} sha256={h} signed_by={signed['key_id']} signature={signed['signature']}")
                else:
                    print(f'Dry-run: built library at {out} sha256={h}')
                return 0

            # Get token from stored tokens if not provided
            if not token:
                token_file=Path.home()/'.pealang'/'registry_tokens.json'
                if token_file.exists():
                    try:
                        tokens=_json.loads(token_file.read_text())
                        token=tokens.get(registry)
                    except Exception:
                        token=None

            if not token:
                print('Error: No registry token. Use --token or pea login first.');return 1

            # Upload to registry
            url=f'{registry}/api/v1/packages/{name}/{version}'
            req=urllib.request.Request(url,data=package_bytes,method='PUT')
            req.add_header('Authorization','Bearer '+token)
            req.add_header('Content-Type','application/octet-stream')
            if signed:
                req.add_header('X-PeaLang-Signature',base64.b64encode(Path(signed['signature']).read_bytes()).decode('ascii'))
            if namespace:req.add_header('X-PeaLang-Namespace',namespace)
            if private:req.add_header('X-PeaLang-Visibility','private')
            if allowed:req.add_header('X-PeaLang-Allow',','.join(allowed))

            try:
                with urllib.request.urlopen(req) as resp:
                    if resp.status==201:
                        result=_json.loads(resp.read().decode())
                        print(f'Published {result["name"]} {result["version"]} (sha256={result["sha256"]})')
                    else:
                        print(f'Upload failed: HTTP {resp.status}');return 1
            except urllib.error.HTTPError as e:
                body=e.read().decode() if e.fp else ''
                print(f'Upload failed: HTTP {e.code} {body}');return 1
            except Exception as e:
                print(f'Upload failed: {e}');return 1

            return 0

        if c=='search':

            import urllib.request, json as _json

            query=argv[1] if len(argv)>1 else None
            registry='http://127.0.0.1:8788'
            token=None

            i=2
            while i+1<len(argv):
                if argv[i]=='--registry':registry=argv[i+1];i+=2;continue
                if argv[i]=='--token':token=argv[i+1];i+=2;continue
                i+=1

            if not query:
                print('Usage: pea search <query> [--registry URL] [--token TOKEN]');return 1

            url=f'{registry}/api/v1/packages'
            request=urllib.request.Request(url)
            if token:request.add_header('Authorization','Bearer '+token)
            try:
                with urllib.request.urlopen(request) as resp:
                    data=_json.loads(resp.read().decode())
                    pkgs=data.get('packages',{})
                    matches={k:v for k,v in pkgs.items() if query.lower() in k.lower()}
                    if not matches:
                        print(f'No packages matching "{query}"')
                    else:
                        for name,versions in sorted(matches.items()):
                            for v in versions:
                                print(f'{name} {v["version"]} (sha256={v["sha256"][:12]}...)')
            except Exception as e:
                print(f'Search failed: {e}');return 1

            return 0

        if c=='browse':

            import urllib.request, json as _json

            registry='http://127.0.0.1:8788'
            token=None

            i=1
            while i+1<len(argv):
                if argv[i]=='--registry':registry=argv[i+1];i+=2;continue
                if argv[i]=='--token':token=argv[i+1];i+=2;continue
                i+=1

            url=f'{registry}/api/v1/packages'
            request=urllib.request.Request(url)
            if token:request.add_header('Authorization','Bearer '+token)
            try:
                with urllib.request.urlopen(request) as resp:
                    data=_json.loads(resp.read().decode())
                    pkgs=data.get('packages',{})
                    if not pkgs:
                        print('No packages available')
                    else:
                        for name,versions in sorted(pkgs.items()):
                            latest=versions[0] if versions else {}
                            print(f'{name} {latest.get("version","?")} (sha256={latest.get("sha256","?")[:12]}...)')
            except Exception as e:
                print(f'Browse failed: {e}');return 1

            return 0

        if c=='login':

            import json as _json

            token=argv[1] if len(argv)>1 else None
            registry='http://127.0.0.1:8788'

            i=2
            while i+1<len(argv):
                if argv[i]=='--registry':registry=argv[i+1];i+=2;continue
                i+=1

            if not token:
                print('Usage: pea login <token> [--registry URL]');return 1

            token_dir=Path.home()/'.pealang'
            token_dir.mkdir(parents=True,exist_ok=True)
            token_file=token_dir/'registry_tokens.json'

            tokens={}
            if token_file.exists():
                try:
                    tokens=_json.loads(token_file.read_text())
                except Exception:
                    tokens={}

            tokens[registry]=token
            token_file.write_text(_json.dumps(tokens,indent=2))
            print(f'Logged in to {registry}')

            return 0

        if c=='logout':

            import json as _json

            registry='http://127.0.0.1:8788'

            i=1
            while i+1<len(argv):
                if argv[i]=='--registry':registry=argv[i+1];i+=2;continue
                i+=1

            token_file=Path.home()/'.pealang'/'registry_tokens.json'

            if token_file.exists():
                try:
                    tokens=_json.loads(token_file.read_text())
                except Exception:
                    tokens={}
                if registry in tokens:
                    del tokens[registry]
                    token_file.write_text(_json.dumps(tokens,indent=2))
                    print(f'Logged out from {registry}')
                else:
                    print(f'Not logged in to {registry}')
            else:
                print(f'Not logged in to {registry}')

            return 0

        if c=='portal':

            from .dev_portal import serve

            host='127.0.0.1';port=8789;storage='./portal-storage'

            i=1

            while i+1<len(argv):

                if argv[i]=='--host':host=argv[i+1];i+=2;continue

                if argv[i]=='--port':port=int(argv[i+1]);i+=2;continue

                if argv[i]=='--storage':storage=argv[i+1];i+=2;continue

                i+=1

            serve(host=host,port=port,storage_dir=storage)

            serve(host=host,port=port,storage_dir=storage)

            return 0

        if c=='market':

            from .marketplace import create_marketplace
            import json as _json

            sub=argv[1] if len(argv)>1 else None

            if sub=='list':

                tag=argv[2] if len(argv)>2 else None
                author=argv[3] if len(argv)>3 else None
                sort=argv[4] if len(argv)>4 else 'downloads'

                mp=create_marketplace()
                libs=mp.list_libraries(tag=tag, author=author, sort_by=sort)

                for lib in libs:
                    print(f'{lib.name} {lib.version} - {lib.description[:60]}')
                    print(f'  Author: {lib.author} | Downloads: {lib.downloads} | Rating: {lib.rating:.1f} ({lib.rating_count})')
                    print(f'  Tags: {", ".join(lib.tags)}')
                    print()

                return 0

            if sub=='search':

                query=argv[2] if len(argv)>2 else None

                if not query:

                    print('Usage: pea market search <query>');return 1

                mp=create_marketplace()
                results=mp.search_libraries(query)

                if not results:
                    print(f'No libraries matching "{query}"')
                else:
                    for lib in results:
                        print(f'{lib.name} {lib.version} - {lib.description[:60]}')
                        print(f'  Author: {lib.author} | Downloads: {lib.downloads} | Rating: {lib.rating:.1f}')

                return 0

            if sub=='rate':

                name=argv[2] if len(argv)>2 else None
                version=argv[3] if len(argv)>3 else None
                rating=argv[4] if len(argv)>4 else None
                reviewer=argv[5] if len(argv)>5 else 'anonymous'
                comment=argv[6] if len(argv)>6 else ''

                if not name or not version or not rating:

                    print('Usage: pea market rate <name> <version> <rating> [reviewer] [comment]');return 1

                try:

                    rating_int=int(rating)

                except ValueError:

                    print(f'Invalid rating: {rating}');return 1

                mp=create_marketplace()

                try:

                    r=mp.rate_library(name, version, rating_int, reviewer, comment)

                    print(f'Rated {name} {version}: {r.rating}/5 by {r.reviewer}')

                except ValueError as e:

                    print(f'Error: {e}');return 1

                return 0

            if sub=='info':

                name=argv[2] if len(argv)>2 else None

                if not name:

                    print('Usage: pea market info <name>');return 1

                mp=create_marketplace()

                lib=mp.get_library(name)

                if not lib:

                    print(f'Library {name} not found');return 1

                print(f'{lib.name} {lib.version}')
                print(f'  Author: {lib.author}')
                print(f'  Description: {lib.description}')
                print(f'  Downloads: {lib.downloads}')
                print(f'  Rating: {lib.rating:.1f} ({lib.rating_count} ratings)')
                print(f'  Tags: {", ".join(lib.tags)}')
                if lib.license: print(f'  License: {lib.license}')
                if lib.homepage: print(f'  Homepage: {lib.homepage}')
                if lib.repository: print(f'  Repository: {lib.repository}')

                return 0

            if sub=='register':

                name=argv[2] if len(argv)>2 else None
                version=argv[3] if len(argv)>3 else None
                description=argv[4] if len(argv)>4 else None
                author=argv[5] if len(argv)>5 else None
                tags=argv[6].split(',') if len(argv)>6 else []

                if not name or not version or not description or not author:
                    print('Usage: pea market register <name> <version> <description> <author> [tags]');return 1

                mp=create_marketplace()
                lib=mp.register_library(name, version, description, author, tags)
                print(f'Registered {lib.name} {lib.version}')
                return 0

            if sub=='download':
                name=argv[2] if len(argv)>2 else None
                if not name:
                    print('Usage: pea market download <name>');return 1
                mp=create_marketplace()
                mp.download_library(name)
                print(f'Recorded download for {name}')
                return 0

            print('Usage: pea market list|search|rate|info|register|download');return 1

        if len(argv)==1 and argv[0].endswith('.peac'):

            from .bytecode import BytecodeModule

            from .vm import VirtualMachine

            VirtualMachine(print).run(BytecodeModule.load(argv[0]));return 0

        allow='--allow-process' in argv

        if allow:argv.remove('--allow-process')

        if len(argv)!=1:print('Usage: pea [run|eval|repl|check|lint|fmt|test|compile|vm|dis|init|new|serve-web|doctor|health|help|quickstart|scaffold|templates|info|project|docs|registry|publish|search|browse|login|logout|ext|portal|market|analyze|web-openapi|hash|tree|env|typecheck|typecheck-project|readiness|audit|workspace|cache|plugin|stdlib] ...',file=sys.stderr);return 2

        return run_file(argv[0],allow)

    except (PeaError,OSError) as e:_print_error(e);return 1

if __name__=='__main__':raise SystemExit(main())

