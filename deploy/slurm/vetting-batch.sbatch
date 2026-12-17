#!/bin/bash
# Run a JSONL file through VETTING on one GPU node, with the model served by vLLM on the same
# node, so no data leaves the cluster. Adapt the #SBATCH lines (partition, account, GPU type)
# and how vLLM is loaded (module, conda or venv) to your cluster.
#
#   apptainer pull vetting.sif docker://ghcr.io/hichipli/vetting-python:latest   # once
#   sbatch vetting-batch.sbatch                                                     # submit
#
# Re-submitting after a time-out resumes: ids already in results.jsonl are skipped.
#SBATCH --job-name=vetting-batch
#SBATCH --gpus=1
#SBATCH --cpus-per-task=8
#SBATCH --mem=48gb
#SBATCH --time=04:00:00
#SBATCH --output=vetting-%j.log
set -euo pipefail

MODEL=${MODEL:-Qwen/Qwen3-8B}      # set chat: vllm/<this model> in vetting.yaml
IMAGE=${IMAGE:-vetting.sif}

# 1. Serve the model on this node with vLLM's OpenAI-compatible server.
vllm serve "$MODEL" --port 8001 > "vllm-$SLURM_JOB_ID.log" 2>&1 &
VLLM_PID=$!
trap 'kill $VLLM_PID' EXIT
until curl -sf http://127.0.0.1:8001/health > /dev/null; do sleep 10; done

# 2. Run the conversations. Without Apptainer: pip install vetting-python, drop "apptainer exec".
export VLLM_BASE_URL=http://127.0.0.1:8001/v1
apptainer exec "$IMAGE" vetting-cli batch prompts.jsonl -o results.jsonl \
  --config vetting.yaml --profile homework-tutor --concurrency 16
