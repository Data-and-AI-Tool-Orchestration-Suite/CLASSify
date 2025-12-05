from clearml import Task, Dataset
from clearml_agent.backend_api.session.client import APIClient
from utils import *
import os
import subprocess
import run_job
import sys

# config = configparser.ConfigParser()
# config.read('config.ini')
# server_ip = config.get('API Server', 'api_ip')
# server_port = config.get('API Server', 'api_port')
 
#server = 'http://localhost:5050'
def check_queue():
    print("Checking queue")
    dataset_project = 'ml_classifier_trainer'
    client = APIClient()
 
    queues = client.queues
 
    queue_id = None
    for q in queues.get_all():
        if q.name == 'ml_classifier_trainer_queue':
            queue_id = q.id
 
    ml_train_class_queue = queues.get_by_id(queue_id)
    task_queue = ml_train_class_queue.get_next_task()
 
    task_id = None
    if task_queue.response._property_entry == None:
        pass
    else:
        task_id = task_queue.response._property_entry.task
 
    if task_id != None:
        run_job.main(task_id)
        #os.system(f"/home/admu238/classify/run_sbatch.sh {task_id}")
        #result1 = subprocess.run(f"module add slurm", shell=True)
        #result1 = subprocess.run('whoami', shell=True, capture_output=True, text=True)
        #print(result1.stdout.strip())
        #try:
        #    result = subprocess.run(f"SLURM_CONF=/cm/shared/apps/slurm/var/etc/slurm/slurm.conf /cm/shared/apps/slurm/23.02.5/bin/sbatch /project/vbu231_dgxclass24/classify.sh {task_id}", shell=True, capture_output=True, text=True)
        #except subprocess.CalledProcessError as e:
        #    print(e.stderr)
        #print(result)
        sys.exit(1) #Exit code to indicate a job was run
    else:
        print("Nothing in queue")
        sys.exit(0) #Exit code to indicate no job was run
 
check_queue()
