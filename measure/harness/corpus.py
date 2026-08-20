"""A fixed synthetic repository the agent explores.

The corpus is frozen so the task is identical across every run, every depth and
every provider. Any variation in cost then comes from the loop, not the input.
"""

FILES = {
    "README.md": (
        "# ledgerkit\n\n"
        "A small double-entry accounting core. Accounts hold balances, entries move\n"
        "value between them, and every entry must sum to zero.\n\n"
        "## Layout\n"
        "- `src/account.py` account model and balance arithmetic\n"
        "- `src/entry.py` journal entries and the zero-sum rule\n"
        "- `src/ledger.py` the ledger, posting and querying\n"
        "- `src/errors.py` the exception hierarchy\n"
        "- `tests/test_ledger.py` behaviour of posting and rollback\n"
    ),
    "src/account.py": (
        "from decimal import Decimal\n\n"
        "class Account:\n"
        "    def __init__(self, code, name, kind):\n"
        "        self.code = code\n"
        "        self.name = name\n"
        "        self.kind = kind          # asset, liability, equity, income, expense\n"
        "        self.balance = Decimal('0')\n\n"
        "    def apply(self, amount):\n"
        "        # assets and expenses increase on debit, the rest on credit\n"
        "        sign = 1 if self.kind in ('asset', 'expense') else -1\n"
        "        self.balance += Decimal(amount) * sign\n"
        "        return self.balance\n\n"
        "    def __repr__(self):\n"
        "        return f'<Account {self.code} {self.name} {self.balance}>'\n"
    ),
    "src/entry.py": (
        "from decimal import Decimal\n"
        "from .errors import UnbalancedEntry\n\n"
        "class Line:\n"
        "    def __init__(self, account_code, amount):\n"
        "        self.account_code = account_code\n"
        "        self.amount = Decimal(amount)\n\n"
        "class Entry:\n"
        "    def __init__(self, date, memo, lines):\n"
        "        self.date = date\n"
        "        self.memo = memo\n"
        "        self.lines = lines\n"
        "        self.validate()\n\n"
        "    def validate(self):\n"
        "        total = sum(l.amount for l in self.lines)\n"
        "        if total != 0:\n"
        "            raise UnbalancedEntry(f'lines sum to {total}, expected 0')\n"
    ),
    "src/ledger.py": (
        "from .errors import UnknownAccount\n\n"
        "class Ledger:\n"
        "    def __init__(self):\n"
        "        self.accounts = {}\n"
        "        self.journal = []\n\n"
        "    def add_account(self, account):\n"
        "        self.accounts[account.code] = account\n\n"
        "    def post(self, entry):\n"
        "        for line in entry.lines:\n"
        "            if line.account_code not in self.accounts:\n"
        "                raise UnknownAccount(line.account_code)\n"
        "        for line in entry.lines:\n"
        "            self.accounts[line.account_code].apply(line.amount)\n"
        "        self.journal.append(entry)\n\n"
        "    def trial_balance(self):\n"
        "        return {c: a.balance for c, a in self.accounts.items()}\n"
    ),
    "src/errors.py": (
        "class LedgerError(Exception):\n"
        "    pass\n\n"
        "class UnbalancedEntry(LedgerError):\n"
        "    pass\n\n"
        "class UnknownAccount(LedgerError):\n"
        "    def __init__(self, code):\n"
        "        super().__init__(f'no account with code {code}')\n"
        "        self.code = code\n"
    ),
    "tests/test_ledger.py": (
        "from src.account import Account\n"
        "from src.entry import Entry, Line\n"
        "from src.ledger import Ledger\n\n"
        "def build():\n"
        "    led = Ledger()\n"
        "    led.add_account(Account('1000', 'Cash', 'asset'))\n"
        "    led.add_account(Account('4000', 'Sales', 'income'))\n"
        "    return led\n\n"
        "def test_post_moves_balances():\n"
        "    led = build()\n"
        "    led.post(Entry('2026-01-01', 'sale', [Line('1000', 100), Line('4000', -100)]))\n"
        "    assert led.trial_balance()['1000'] == 100\n"
    ),
}

TASK = (
    "You are exploring a small repository. Use the tools to look at it, then "
    "write a short summary of what the project does and how it is organised. "
    "Keep the final answer under 120 words."
)


def list_files() -> str:
    return "\n".join(sorted(FILES))


def read_file(path: str) -> str:
    return FILES.get(path, f"error: no such file: {path}")


TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "list_files",
            "description": "List every file path in the repository.",
            "parameters": {"type": "object", "properties": {}, "required": []},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "read_file",
            "description": "Read one file from the repository.",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "Path as given by list_files."}
                },
                "required": ["path"],
            },
        },
    },
]

DISPATCH = {"list_files": lambda **_: list_files(), "read_file": read_file}
