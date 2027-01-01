"""Prepare a private Space source directory from an immutable local Git tree."""
import argparse
import hashlib
from pathlib import Path
import re
import subprocess

ROOT = Path(__file__).resolve().parents[3]
HOST = 'app child_policy runtime_identity space_parent space_probe stage_transport tensor_broker tensor_client tensor_worker verified_evaluation'
SHARED = ('custom_training_dependencies custom_training_job custom_training_plan custom_training_process '
          'custom_training_source owner_hf_evaluation owner_hf_input owner_hf_output_verify owner_hf_plan_binding '
          'owner_hf_recovery owner_hf_sender owner_kaggle_input owner_kaggle_metadata owner_kaggle_output_verify '
          'owner_kaggle_submit owner_source_bundle owner_source_runner')


def build(commit, destination):
    if not re.fullmatch('[a-f0-9]{40}',commit):
        raise ValueError('full_commit_required')
    def git(*args):
        return subprocess.check_output(['git','-C',str(ROOT),*args])
    if git('rev-parse','HEAD').decode().strip()!=commit:
        raise ValueError('commit_mismatch')
    files = {}
    for folder,names in [('workloads/hf-owner',HOST),('sites/gpu-control-sites/modal',SHARED)]:
        for name in names.split():
            path=folder+'/'+name+'.py'
            if not git('ls-tree',commit,'--',path).startswith(b'100644 blob '):
                raise ValueError('invalid_source_type')
            data=git('show',commit+':'+path)
            compile(data,path,'exec')
            files[name+'.py']=data
    files['README.md']=b'---\ntitle: GPU Control Owner Eval\nsdk: gradio\nsdk_version: 6.32.0\npython_version: "3.12"\napp_file: app.py\n---\nPrivate evaluation host.\n'
    files['requirements.txt']=b'packaging==25.0\nspaces==0.52.1\ntorch==2.11.0\n'
    destination.mkdir(mode=0o700,exist_ok=False)
    for name,data in files.items():
        (destination/name).write_bytes(data)
    return {name:hashlib.sha256(data).hexdigest() for name,data in files.items()}


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--commit',required=True)
    parser.add_argument('--destination',type=Path,required=True)
    args=parser.parse_args()
    print('Private Space files prepared:',len(build(args.commit,args.destination)))
