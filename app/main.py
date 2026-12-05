from openai import OpenAI
import subprocess
import argparse
import json
import yaml
import sys
import os

API_KEY = os.getenv("OPENROUTER_API_KEY")
BASE_URL = os.getenv("OPENROUTER_BASE_URL", default="https://openrouter.ai/api/v1")
MODEL = os.getenv("OPENROUTER_MODEL", default="anthropic/claude-haiku-5.5")

def main():
    p = argparse.ArgumentParser()
    p.add_argument("-p", required=True)
    args = p.parse_args()

    if not API_KEY:
        raise RuntimeError(
            "OPENROUTER_API_KEY is not set."
        )
    client = OpenAI(api_key=API_KEY, base_url=BASE_URL, max_retries=8)
    
    skills_dir = ".claude/skills"
    skill_lines = []
    
    if os.path.exists(skills_dir):
            skill_names = os.listdir(skills_dir)
            for name in skill_names:
                skill_path = os.path.join(skills_dir, name, "SKILL.md")
                skill_text = open(skill_path).read()
                front = skill_text.split("---", 2)[1]
                meta = yaml.safe_load(front)
                skill_lines.append(f"- {meta['name']}: {meta['description']}")
    skill_prompt = "You have access to the following skills:\n\n" + "\n".join(skill_lines)

    prompt = args.p
    if prompt.startswith("/"):
        skill_name = prompt[1:].split()[0] if prompt[1:].split() else ""
        skill_path = os.path.join(skills_dir, skill_name, "SKILL.md")
        if skill_name and os.path.isfile(skill_path):
            # level 2 disclosure: only the invoked skill's body (after closing ---)
            prompt = open(skill_path).read().split("---", 2)[2].strip()

    conv_history = [{"role": "user", "content": prompt}]
    if skill_lines:
        conv_history.insert(0, {"role": "system", "content": skill_prompt})
    
    # Progress log
    print("Haiku generating the response...", file=sys.stderr)

    # Agent loop: ask model -> run requested tools -> repeat until model answers without tool calls (a.k.a final response)
    while True:
        chat = client.chat.completions.create(
            model=MODEL,
            messages=conv_history,
            tools=[
                {
                    "type": "function",
                    "function": {
                        "name": "Read",
                        "description": "Read and return the contents of a file",
                        "parameters": {
                            "type": "object",
                            "properties": {
                                "file_path": {
                                    "type": "string",
                                    "description": "The path to the file to read",
                                }
                            },
                            "required": ["file_path"],
                        },
                    },
                },
                {
                    "type": "function",
                    "function": {
                        "name": "Write",
                        "description": "Write content to a file",
                        "parameters": {
                            "type": "object",
                            "required": ["file_path", "content"],
                            "properties": {
                                "file_path": {
                                    "type": "string",
                                    "description": "The path of the file to write to"
                                },
                                "content": {
                                    "type": "string",
                                    "description": "The content to write to the file"
                                }
                            }
                        }
                    }
                },
                {
                    "type": "function",
                    "function": {
                        "name": "Bash",
                        "description": "Execute a shell command",
                        "parameters": {
                            "type": "object",
                            "required": ["command"],
                            "properties": {
                                "command": {
                                    "type": "string",
                                    "description": "The command to execute"
                            }
                        }
                        }
                    }

                },
            ],
        )
        if not chat.choices or len(chat.choices) == 0:
            raise RuntimeError("no choices in response")

        model_response = chat.choices[0].message
        conv_history.append(model_response.model_dump())
        
        if model_response.tool_calls:
            for tool_call in model_response.tool_calls:
                tool_args = json.loads(tool_call.function.arguments)
                
                if tool_call.function.name == "Read":
                    tool_content = open(tool_args["file_path"]).read()
                    conv_history.append({"role": "tool", "tool_call_id": tool_call.id, "content": tool_content})
                
                elif tool_call.function.name == "Write":
                    open(tool_args["file_path"], "w").write(tool_args["content"])
                    tool_content = "File written"
                    conv_history.append({"role": "tool", "tool_call_id": tool_call.id, "content": tool_content})
                
                elif tool_call.function.name == "Bash":
                    tool_result = subprocess.run(tool_args["command"], shell=True, capture_output=True, text=True)
                    tool_content = tool_result.stdout + tool_result.stderr
                    if not tool_content:
                        tool_content = "Command executed successfully"
                    conv_history.append({"role": "tool", "tool_call_id": tool_call.id, "content": tool_content})
        else:
            print(model_response.content)
            break
        
if __name__ == "__main__":
    main()
