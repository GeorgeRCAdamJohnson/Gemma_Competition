import os
import runpy
os.environ['BOK_BRANCH'] = '1'
os.environ['BOK_MODE'] = 'write'
runpy.run_path(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'tools.py'), run_name='__main__')
