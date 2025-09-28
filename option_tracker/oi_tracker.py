"""
Live Options Interest (OI) Tracker for Nifty 50

This script connects to the Flattrade API to track and display live changes in
Open Interest (OI) for Nifty 50 options. It is designed to run in a console
and provides a live-updating table view of OI data for key strike prices.

Features:
- Tracks 5 Nifty option strikes: ATM, 2 ITM (In-The-Money), and 2 OTM (Out-Of-The-Money).
- Displays separate tables for Call options, Put options, and the Nifty index.
- Calculates and shows OI changes over 3, 5, 10, 15, 30-minute, and 3-hour intervals.
- Color-codes cells in red if OI changes exceed predefined thresholds.
- Plays an alert sound when more than 30% of the monitored cells are flagged red.

Setup:
1.  Install the required Python packages:
    pip install -r requirements.txt

2.  Set up your Flattrade API credentials as environment variables:
    - FLATTRADE_USER_ID: Your Flattrade user ID.
    - FLATTRADE_API_TOKEN: Your Flattrade API token.

    For Linux/macOS:
    export FLATTRADE_USER_ID="YOUR_ID"
    export FLATTRADE_API_TOKEN="YOUR_TOKEN"

    For Windows (Command Prompt):
    set FLATTRADE_USER_ID="YOUR_ID"
    set FLATTRADE_API_TOKEN="YOUR_TOKEN"

3.  Run the script from your terminal:
    python oi_tracker.py

"""
import os
import time
import datetime
from flattrade import FlattradeApi
import pandas as pd
from rich.console import Console
from rich.table import Table
from playsound import playsound

# --- Configuration ---
# It is recommended to use environment variables for security.
# Replace "YOUR_USER_ID" and "YOUR_API_TOKEN" only for testing purposes.
USER_ID = os.environ.get("FLATTRADE_USER_ID", "YOUR_USER_ID")
API_TOKEN = os.environ.get("FLATTRADE_API_TOKEN", "YOUR_API_TOKEN")

# --- Global Variables ---
api = None
console = Console()
nifty_history = pd.DataFrame(columns=['timestamp', 'price'])
call_oi_history = pd.DataFrame(columns=['timestamp', 'strike', 'oi'])
put_oi_history = pd.DataFrame(columns=['timestamp', 'strike', 'oi'])

# --- API Client Initialization ---
def initialize_api():
    """Initializes the connection to the Flattrade API."""
    global api
    try:
        if USER_ID == "YOUR_USER_ID" or API_TOKEN == "YOUR_API_TOKEN":
            console.print("[bold yellow]Warning: Using default credentials. Please set your API credentials.[/bold yellow]")

        api = FlattradeApi()
        response = api.set_session(userid=USER_ID, password='', usertoken=API_TOKEN)

        if response and response.get('stat') == 'Ok':
            console.print("[bold green]Successfully connected to Flattrade API.[/bold green]")
            return True
        else:
            console.print(f"[bold red]Failed to connect to Flattrade API: {response.get('emsg', 'Unknown error')}[/bold red]")
            api = None
            return False
    except Exception as e:
        console.print(f"[bold red]An error occurred during API initialization: {e}[/bold red]")
        api = None
        return False

# --- Data Fetching Functions ---
def fetch_nifty_price():
    """Fetches the current Nifty 50 index price."""
    try:
        resp = api.get_quotes(exchange='NSE', token='26000') # Nifty 50 index token
        if resp and resp.get('stat') == 'Ok' and resp.get('lp'):
            return float(resp['lp'])
        else:
            console.print(f"[bold red]Error fetching Nifty price: {resp.get('emsg', 'No LTP found')}[/bold red]")
            return None
    except Exception as e:
        console.print(f"[bold red]Exception fetching Nifty price: {e}[/bold red]")
        return None

def determine_strikes(nifty_price):
    """Determines the 5 relevant strikes based on Nifty price."""
    atm_strike = round(nifty_price / 50) * 50
    return [int(atm_strike + i * 50) for i in range(-2, 3)]

def fetch_oi_data(strikes):
    """Fetches Open Interest for the given strikes for both Call and Put options."""
    oi_data = {'calls': {}, 'puts': {}}
    try:
        atm_strike = strikes[2]
        chain = api.get_option_chain(exchange='NFO', tradingsymbol='NIFTY', strikeprice=atm_strike, count=10)

        if not chain or chain.get('stat') != 'Ok':
            console.print(f"[bold red]Error fetching option chain: {chain.get('emsg', 'No data')}[/bold red]")
            return oi_data

        for strike in strikes:
            call_token, put_token = None, None
            for instrument in chain.get('values', []):
                # Simplified expiry logic: assumes the API returns the nearest expiry first.
                if str(instrument.get('strprc')) == str(strike):
                    if instrument.get('optt') == 'CE' and not call_token:
                        call_token = instrument.get('token')
                    elif instrument.get('optt') == 'PE' and not put_token:
                        put_token = instrument.get('token')
                if call_token and put_token:
                    break

            for opt_type, token in [('calls', call_token), ('puts', put_token)]:
                if token:
                    quote = api.get_quotes(exchange='NFO', token=token)
                    if quote and quote.get('stat') == 'Ok' and 'oi' in quote:
                        oi_data[opt_type][strike] = int(quote['oi'])
    except Exception as e:
        console.print(f"[bold red]Exception fetching OI data: {e}[/bold red]")
    return oi_data

def update_dataframes(nifty_price, oi_data):
    """Updates the pandas DataFrames with the new data and trims old records."""
    global nifty_history, call_oi_history, put_oi_history
    now = pd.to_datetime(datetime.datetime.now())

    new_nifty_row = pd.DataFrame([{'timestamp': now, 'price': nifty_price}])
    nifty_history = pd.concat([nifty_history, new_nifty_row], ignore_index=True)

    for opt_type, history_df in [('calls', call_oi_history), ('puts', put_oi_history)]:
        new_rows = []
        for strike, oi in oi_data.get(opt_type, {}).items():
            if oi is not None:
                new_rows.append({'timestamp': now, 'strike': strike, 'oi': oi})
        if new_rows:
            if opt_type == 'calls':
                call_oi_history = pd.concat([history_df, pd.DataFrame(new_rows)], ignore_index=True)
            else:
                put_oi_history = pd.concat([history_df, pd.DataFrame(new_rows)], ignore_index=True)

    cutoff = now - datetime.timedelta(hours=4) # Keep last 4 hours of data
    nifty_history = nifty_history[nifty_history['timestamp'] > cutoff]
    call_oi_history = call_oi_history[call_oi_history['timestamp'] > cutoff]
    put_oi_history = put_oi_history[put_oi_history['timestamp'] > cutoff]

# --- Calculation Engine ---
def calculate_changes(strikes):
    """Calculates absolute and percentage changes for Nifty and OI."""
    results = {'nifty': {'current': None, 'changes': {}}, 'calls': {s: {'current': None, 'changes': {}} for s in strikes}, 'puts': {s: {'current': None, 'changes': {}} for s in strikes}}
    intervals = {'3 min': 3, '5 min': 5, '10 min': 10, '15 min': 15, '30 min': 30, '3 hours': 180}

    if not nifty_history.empty:
        current_nifty_row = nifty_history.iloc[-1]
        current_nifty, current_ts = current_nifty_row['price'], current_nifty_row['timestamp']
        results['nifty']['current'] = current_nifty
        for name, mins in intervals.items():
            past_rows = nifty_history[nifty_history['timestamp'] <= current_ts - datetime.timedelta(minutes=mins)]
            if not past_rows.empty:
                past_nifty = past_rows.iloc[-1]['price']
                if past_nifty > 0:
                    abs_chg = current_nifty - past_nifty
                    pct_chg = (abs_chg / past_nifty) * 100
                    results['nifty']['changes'][name] = (abs_chg, pct_chg)

    for opt_type, df in [('calls', call_oi_history), ('puts', put_oi_history)]:
        for strike in strikes:
            strike_df = df[df['strike'] == strike]
            if not strike_df.empty:
                current_row = strike_df.iloc[-1]
                current_oi, current_ts = current_row['oi'], current_row['timestamp']
                results[opt_type][strike]['current'] = current_oi
                for name, mins in intervals.items():
                    past_rows = strike_df[strike_df['timestamp'] <= current_ts - datetime.timedelta(minutes=mins)]
                    if not past_rows.empty:
                        past_oi = past_rows.iloc[-1]['oi']
                        if past_oi > 0:
                            abs_chg = current_oi - past_oi
                            pct_chg = (abs_chg / past_oi) * 100
                            results[opt_type][strike]['changes'][name] = (abs_chg, pct_chg)
    return results

# --- UI, Alerts, and Display ---
THRESHOLDS = {'3 min': 10, '5 min': 12, '10 min': 15, '15 min': 30, '30 min': 30, '3 hours': 100}

def _add_option_rows(table, results, strikes, option_type):
    """Helper to populate call or put option tables."""
    red_cells = 0
    atm_strike = strikes[2]
    for strike in sorted(strikes):
        data = results[option_type].get(strike, {})
        row_data = [f"[bold]{strike}[/bold]", f"{data.get('current', 'N/A'):,}"]
        for interval, threshold in THRESHOLDS.items():
            change_data = data.get('changes', {}).get(interval)
            if change_data:
                abs_chg, pct_chg = change_data
                cell_text = f"{pct_chg:+.2f}%\n({abs_chg:+,})"
                if pct_chg > threshold:
                    row_data.append(f"[bold red]{cell_text}[/bold red]")
                    red_cells += 1
                else:
                    row_data.append(cell_text)
            else:
                row_data.append("-")
        table.add_row(*row_data, style="on grey23" if strike == atm_strike else "")
    return red_cells, len(strikes) * len(THRESHOLDS)

def display_tables(results, strikes):
    """Displays the live data in three Rich tables."""
    os.system('cls' if os.name == 'nt' else 'clear')
    console.print(f"\n[bold cyan]Live Option Interest Tracker - {time.strftime('%Y-%m-%d %H:%M:%S')}[/bold cyan]")

    call_table = Table(title="[bold magenta]Call Options OI Change[/bold magenta]", header_style="bold blue", border_style="green")
    put_table = Table(title="[bold magenta]Put Options OI Change[/bold magenta]", header_style="bold blue", border_style="green")
    for tbl in [call_table, put_table]:
        tbl.add_column("Strike", style="dim", width=10)
        tbl.add_column("Current OI", justify="right")
        for i in THRESHOLDS: tbl.add_column(i, justify="right")

    red_calls, total_calls = _add_option_rows(call_table, results, strikes, 'calls')
    red_puts, total_puts = _add_option_rows(put_table, results, strikes, 'puts')

    nifty_table = Table(title="[bold magenta]Nifty Index Change[/bold magenta]", show_header=False, border_style="yellow", width=50)
    nifty_table.add_column("Metric", style="dim")
    nifty_table.add_column("Value", justify="right")
    nifty_data = results['nifty']
    if nifty_data.get('current'):
        nifty_table.add_row("Current Price", f"[bold]{nifty_data['current']:.2f}[/bold]")
        for interval, change in nifty_data.get('changes', {}).items():
            cell_text = f"{change[0]:+.2f} ({change[1]:+.2f}%)" if change else "-"
            nifty_table.add_row(f"Change ({interval})", cell_text)

    console.print(call_table)
    console.print(put_table)
    console.print(nifty_table)
    return red_calls + red_puts, total_calls + total_puts

def check_alerts(red_cells, total_cells):
    """Plays an alert sound if the percentage of red cells exceeds 30%."""
    if total_cells > 0 and (red_cells / total_cells) * 100 > 30:
        try:
            alert_file = os.path.join(os.path.dirname(__file__), 'alert.wav')
            if os.path.exists(alert_file):
                console.print(f"\n[bold red]ALERT: More than 30% of cells are red! Playing sound...[/bold red]")
                playsound(alert_file)
            else:
                console.print(f"\n[bold yellow]Alert condition met, but 'alert.wav' not found.[/bold yellow]")
        except Exception as e:
            console.print(f"[bold yellow]Could not play alert sound: {e}[/bold yellow]")

# --- Main Application Logic ---
def main():
    """Main function to run the OI tracker."""
    if not initialize_api():
        console.print("[bold red]Exiting script due to API connection failure.[/bold red]")
        return

    while True:
        try:
            nifty_price = fetch_nifty_price()
            if nifty_price is None:
                console.print("[bold yellow]Could not fetch Nifty price. Retrying in 60s.[/bold yellow]")
                time.sleep(60)
                continue

            strikes = determine_strikes(nifty_price)
            oi_data = fetch_oi_data(strikes)

            update_dataframes(nifty_price, oi_data)

            analysis_results = calculate_changes(strikes)
            red_count, total_count = display_tables(analysis_results, strikes)
            check_alerts(red_count, total_count)

            console.print(f"\nLast updated: {time.strftime('%H:%M:%S')}. Next update in 60 seconds...")
            time.sleep(60)

        except KeyboardInterrupt:
            console.print("\n[bold yellow]Tracker stopped by user.[/bold yellow]")
            break
        except Exception as e:
            console.print(f"[bold red]An unexpected error occurred in main loop: {e}[/bold red]")
            console.print("[bold yellow]Restarting loop in 30 seconds...[/bold yellow]")
            time.sleep(30)

if __name__ == "__main__":
    main()