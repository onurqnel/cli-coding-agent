from report import format_report
from sales import sales_rows


def main() -> None:
    print(format_report(sales_rows(), "Quarterly sales", width="30"))


if __name__ == "__main__":
    main()
