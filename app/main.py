from openai import OpenAI   # OpenRouter speaks the OpenAI API which works as client
import subprocess           # Runs shell commands for the Bash tools
import argparse             # Parses command-line flags (-p)
import json                 # Tool-call arguments arrives as a JSON string
import yaml                 # Parses the YAML frontmatter at the top of each SKILL.md
import sys                  # sys.stderr, for progress logs
import os                   # Environment variables, paths, directory listing

API_KEY = os.getenv("OPENROUTER_API_KEY")
BASE_URL = os.getenv("OPENROUTER_BASE_URL", default="https://openrouter.ai/api/v1")
MODEL = os.getenv("OPENROUTER_MODEL", default="anthropic/claude-haiku-5.5")

# Fills a skill body's placeholders with the user's arguments.
def substitute_args(body, args):
    for i in reversed(range(100)):
        if i < len(args):
            value = args[i]
        else:
            value = ""
        body = body.replace(f"$ARGUMENTS[{i}]", value)   
        body = body.replace(f"${i}", value)              
    all_args = " ".join(args)    
    body = body.replace("$ARGUMENTS", all_args)
    return body

def main():
    # The program runs as `main.py -p "<prompt>"
    p = argparse.ArgumentParser()
    p.add_argument("-p", required=True)
    args = p.parse_args()   # args.p now holds the prompt string

    if not API_KEY:
        raise RuntimeError(
            "OPENROUTER_API_KEY is not set."
        )
    # SDK automatically retries failed requests
    client = OpenAI(api_key=API_KEY, base_url=BASE_URL, max_retries=8)

    # Each skill lives in .claude/skills/<name>/SKILL.md:
    #
    #   ---
    #   name: greet
    #   description: What this skill does
    #   ---
    #   The skill's instructions (the "body")...
    #
    # At startup we only tell the model each skill's name + description.
    # The full body stays on disk until the skill is actually used.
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
    
    # A prompt starting with "/" invokes a skill by name: "/greet Alice Bob"
    # Runs the "greet" skill with the arguments ["Alice", "Bob"].
    # We then replace the prompt with that skill's body.
    # Model sees full instructions only when they're actually needed.
    if prompt.startswith("/"):
        parts = prompt[1:].split()
        if parts:               
            skill_name = parts[0]  
        else:
            skill_name = ""     
        skill_args = parts[1:]        
        skill_path = os.path.join(skills_dir, skill_name, "SKILL.md")
        # Unknown skill? Then the prompt goes to the model unchanged.
        if skill_name and os.path.isfile(skill_path):
            body = open(skill_path).read().split("---", 2)[2].strip()
            prompt = substitute_args(body, skill_args)
                        
    # The conversation history is the model's only memory.
    # Every request re-sends the whole list. Message roles:
    #   system    - instructions for the model
    #   user      - what the human asked
    #   assistant - the model's replies (text and/or tool calls)
    #   tool      - results of the tools we ran on the model's behalf
    conv_history = [{"role": "user", "content": prompt}]
    if skill_lines:
        # The system message goes first, so insert it at index 0.
        conv_history.insert(0, {"role": "system", "content": skill_prompt})

    # Progress log. It goes to stderr so stdout contains only the final answer
    print("Haiku generating the response...", file=sys.stderr)

    # Agent loop: ask model -> run requested tools -> repeat until model answers without tool calls (final response).
    while True:
        chat = client.chat.completions.create(
            model=MODEL,
            messages=conv_history,
            # Tool definitions. This is all the model knows about each tool:
            # Name, what it does, and a JSON Schema describing its parameters.
            # The schema tells the model which arguments to produce and in what shape.
            # They're sent with every request because the API remembers nothing between calls.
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

        # The API requires every "tool" message to come after the assistant message
        # that requested it, so this must be appended before the tool results.
        model_response = chat.choices[0].message
        conv_history.append(model_response.model_dump()) # Converts the SDK's pydantic object into a dict.
        
        if model_response.tool_calls:
            # The model can request several tools in one turn. 
            # Run each one and append one "tool" message per call.
            for tool_call in model_response.tool_calls:
                # Arguments arrive as a JSON *string* ({"file_path": "a.txt"}).
                tool_args = json.loads(tool_call.function.arguments)
                if tool_call.function.name == "Read":
                    tool_content = open(tool_args["file_path"]).read()
                    conv_history.append({"role": "tool", "tool_call_id": tool_call.id, "content": tool_content})

                elif tool_call.function.name == "Write":
                    # Mode "w" creates the file, or overwrites it if it already exists.
                    open(tool_args["file_path"], "w").write(tool_args["content"])
                    # Every tool call needs a result, so send a short confirmation.
                    tool_content = "File written"
                    conv_history.append({"role": "tool", "tool_call_id": tool_call.id, "content": tool_content})

                elif tool_call.function.name == "Bash":
                    # No sandbox and no timeout. The model can run any command on this machine.
                    tool_result = subprocess.run(tool_args["command"], shell=True, capture_output=True, text=True)
                    # Include stderr so the model sees error messages and can fix its command.
                    tool_content = tool_result.stdout + tool_result.stderr
                    # Commands like `mkdir` print nothing. Send a placeholder so the model doesn't get an empty result.
                    
                    if not tool_content:
                        tool_content = "Command executed successfully"
                    conv_history.append({"role": "tool", "tool_call_id": tool_call.id, "content": tool_content})
        else:
            # Print its final answer to stdout and stop.
            print(model_response.content)
            break

if __name__ == "__main__":
    main()
