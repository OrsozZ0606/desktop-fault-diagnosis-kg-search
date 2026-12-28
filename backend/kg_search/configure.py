"""Run `python -m kg_search.configure` from backend. The key is never echoed."""
import getpass

from .llm import PROJECT_ROOT


def main():
    path = PROJECT_ROOT / '.env.local'
    if path.exists() and 'DEEPSEEK_API_KEY=' in path.read_text(encoding='utf-8-sig'):
        if input('已有本地配置，替换 DeepSeek 密钥？输入 yes 确认：').strip() != 'yes':
            return
    key = getpass.getpass('输入 DeepSeek API Key（隐藏输入）：').strip()
    if not key or any(c.isspace() for c in key):
        raise SystemExit('密钥为空或含空白，未保存。')
    # Preserve unrelated local configuration.
    previous = path.read_text(encoding='utf-8-sig').splitlines() if path.exists() else []
    preserved = [line for line in previous if line.partition('=')[0].strip() not in
                 {'DEEPSEEK_API_KEY', 'DEEPSEEK_BASE_URL', 'DEEPSEEK_MODEL'}]
    path.write_text('\n'.join(preserved + ['DEEPSEEK_API_KEY=' + key,
                    'DEEPSEEK_BASE_URL=https://api.deepseek.com', 'DEEPSEEK_MODEL=deepseek-flash', '']), encoding='utf-8')
    print('已保存到被 Git 忽略的本地配置；不会显示密钥。服务下次请求自动读取，无需重启。')


if __name__ == '__main__':
    main()
