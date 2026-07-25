import asyncio
import os
import json
import ollama
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

WORKSPACE_PATH = os.path.abspath("./workspace")

server_params = StdioServerParameters(
    command="npx",
    args=["-y", "@modelcontextprotocol/server-filesystem", WORKSPACE_PATH]
)

async def run_agent():
    print(f"🚀 Initializing MCP Filesystem server tracking: {WORKSPACE_PATH}")
    
    async with stdio_client(server_params) as (read_stream, write_stream):
        async with ClientSession(read_stream, write_stream) as session:
            await session.initialize()
            
            mcp_tools = await session.list_tools()
            
            ollama_tools = []
            for tool in mcp_tools.tools:
                ollama_tools.append({
                    "type": "function",
                    "function": {
                        "name": tool.name,
                        "description": tool.description,
                        "parameters": tool.inputSchema
                    }
                })

            messages = [
                {"role": "system", "content": f"You are a helpful research assistant. You have access to local files in {WORKSPACE_PATH} through your tools. Always use your available tools to read input.txt and write your final report to report.md inside the workspace. Do not just chat; invoke the tools."},
                {"role": "user", "content": "Please read 'input.txt' in my workspace, perform the research requested in it, and write your comprehensive notes to a new file called 'report.md'."}
            ]

            print("🧠 Asking local Ollama model to plan the task...")
            
            response = ollama.chat(
                model="qwen2.5-coder:7b",
                messages=messages,
                tools=ollama_tools
            )

            response_message = response['message']
            messages.append(response_message)

            # --- ROBUST TOOL DETECTION EXTRACTION ---
            tool_calls = []
            
            # Scenario A: Standard Ollama tool call format
            if response_message.get('tool_calls'):
                tool_calls = response_message['tool_calls']
            
            # Scenario B: Raw string or dictionary tool fallback (what your model did)
            elif response_message.get('content'):
                content = response_message['content']
                # If the model returned a string representation of a dict, try parsing it
                if isinstance(content, str) and content.strip().startswith("{"):
                    try:
                        parsed = json.loads(content)
                        if "name" in parsed:
                            tool_calls = [{"function": parsed}]
                    except Exception:
                        pass
                elif isinstance(content, dict) and "name" in content:
                    tool_calls = [{"function": content}]

            # --- EXECUTE DETECTED TOOLS ---
            if tool_calls:
                for call in tool_calls:
                    # Normalize the structure
                    func_data = call.get('function', call)
                    tool_name = func_data['name']
                    tool_args = func_data['arguments']
                    
                    # Ensure path arguments match what the filesystem tool expects
                    if 'path' in tool_args and not tool_args['path'].startswith('/'):
                        tool_args['path'] = os.path.join(WORKSPACE_PATH, tool_args['path'])

                    print(f"🔧 Model triggered MCP Tool: {tool_name}")
                    
                    tool_result = await session.call_tool(tool_name, tool_args)
                    result_text = tool_result.content[0].text if tool_result.content else ""
                    
                    messages.append({
                        "role": "tool",
                        "name": tool_name,
                        "content": result_text
                    })
                
                print("📝 Feeding data back to generate final report...")
                
                final_response = ollama.chat(
                    model="qwen2.5-coder:7b",
                    messages=messages,
                    tools=ollama_tools 
                )
                
                final_message = final_response['message']
                
                # Check if it wants to execute the final file write tool
                final_tool_calls = final_message.get('tool_calls', [])
                if not final_tool_calls and final_message.get('content'):
                    content = final_message['content']
                    if isinstance(content, str) and content.strip().startswith("{"):
                        try:
                            parsed = json.loads(content)
                            if "name" in parsed: final_tool_calls = [{"function": parsed}]
                        except Exception: pass
                    elif isinstance(content, dict) and "name" in content:
                        final_tool_calls = [{"function": content}]

                if final_tool_calls:
                    for call in final_tool_calls:
                        func_data = call.get('function', call)
                        tool_name = func_data['name']
                        tool_args = func_data['arguments']
                        
                        if 'path' in tool_args and not tool_args['path'].startswith('/'):
                            tool_args['path'] = os.path.join(WORKSPACE_PATH, tool_args['path'])
                            
                        print(f"🔧 Model triggered final MCP Tool: {tool_name}")
                        await session.call_tool(tool_name, tool_args)
                        print("✅ Success! Check your 'workspace' directory for 'report.md'.")
                else:
                    print("📝 Model provided response text directly instead of writing a file:")
                    print(final_message.get('content'))
            else:
                print("❌ Could not parse tool structure. Content was:", response_message.get('content'))

if __name__ == "__main__":
    asyncio.run(run_agent())