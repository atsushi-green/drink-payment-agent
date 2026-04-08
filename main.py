from dotenv import load_dotenv

load_dotenv()

from src.drink_payment_agent.agent import DrinkPaymentAgent
from src.drink_payment_agent.models import ProblemInput, Role


def main():
    # テストケース1: 基本ケース
    problem = ProblemInput(
        total_amount=150000,
        unit=500,
        roles=[
            Role(name="部長", count=2),
            Role(name="課長", count=3),
            Role(name="一般", count=8),
            Role(name="若手", count=5),
            Role(name="ゲスト", count=2, is_guest=True),
        ],
    )

    agent = DrinkPaymentAgent()

    # 初回実行
    state = agent.run(problem)
    print(state["result_text"])

    # 人間フィードバックループ（CLI）
    while True:
        feedback = input(
            "\nフィードバックを入力してください（OKなら空Enter）: "
        ).strip()
        if not feedback:
            agent.finalize(state)
            print("\n✅ 配分が確定しました。")
            break
        state = agent.apply_feedback(state, feedback)
        print(state["result_text"])


if __name__ == "__main__":
    main()
