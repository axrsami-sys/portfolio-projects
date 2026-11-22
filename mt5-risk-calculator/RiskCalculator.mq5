//+------------------------------------------------------------------+
//|                                            RiskCalculator.mq5    |
//|  محاسبه‌گر حجم معامله بر اساس ریسک — اسکریپت MQL5 برای متاتریدر ۵  |
//|  حجم مناسب معامله را از روی درصد ریسک و فاصله حد ضرر حساب می‌کند  |
//|  و نتیجه را روی چارت نشان می‌دهد. با فعال کردن PlaceTrade،        |
//|  معامله هم مستقیم باز می‌شود.                                     |
//+------------------------------------------------------------------+
#property copyright "Emi Sami"
#property version   "1.00"
#property script_show_inputs

#include <Trade\Trade.mqh>

//--- ورودی‌های اسکریپت
input double   RiskPercent      = 1.0;    // درصد ریسک از بالانس در هر معامله
input double   StopLossPoints   = 100.0;  // فاصله حد ضرر (به پوینت)
input ENUM_ORDER_TYPE TradeDirection = ORDER_TYPE_BUY; // جهت معامله
input bool     PlaceTrade       = false;  // معامله باز شود؟ (اگر false فقط محاسبه می‌کند)
input ulong    MagicNumber      = 20261122; // مجیک‌نامبر معامله
input string   TradeComment     = "RiskCalc"; // توضیح معامله

//+------------------------------------------------------------------+
//| حجم معامله را بر اساس ریسک حساب می‌کند                            |
//+------------------------------------------------------------------+
double CalculateLotSize(double risk_money, double sl_points)
{
   double tick_value = SymbolInfoDouble(_Symbol, SYMBOL_TRADE_TICK_VALUE);
   double tick_size  = SymbolInfoDouble(_Symbol, SYMBOL_TRADE_TICK_SIZE);
   double point      = SymbolInfoDouble(_Symbol, SYMBOL_POINT);

   if(tick_value <= 0 || tick_size <= 0 || point <= 0 || sl_points <= 0)
      return 0.0;

   // ضرر هر ۱ لات اگر قیمت به اندازه حد ضرر حرکت کند
   double loss_per_lot = (sl_points * point / tick_size) * tick_value;
   if(loss_per_lot <= 0)
      return 0.0;

   double lots = risk_money / loss_per_lot;

   // نرمال‌سازی حجم با حداقل، حداکثر و گام حجم نماد
   double vol_min  = SymbolInfoDouble(_Symbol, SYMBOL_VOLUME_MIN);
   double vol_max  = SymbolInfoDouble(_Symbol, SYMBOL_VOLUME_MAX);
   double vol_step = SymbolInfoDouble(_Symbol, SYMBOL_VOLUME_STEP);
   if(vol_step <= 0)
      vol_step = 0.01;

   lots = MathFloor(lots / vol_step) * vol_step;
   lots = NormalizeDouble(lots, 2);
   if(lots < vol_min)
      lots = vol_min;
   if(lots > vol_max)
      lots = vol_max;

   return lots;
}

//+------------------------------------------------------------------+
//| نوع فیلینگ مناسب نماد را برمی‌گرداند                              |
//+------------------------------------------------------------------+
ENUM_ORDER_TYPE_FILLING GetFillingMode()
{
   long filling = SymbolInfoInteger(_Symbol, SYMBOL_FILLING_MODE);
   if((filling & SYMBOL_FILLING_FOK) == SYMBOL_FILLING_FOK)
      return ORDER_FILLING_FOK;
   if((filling & SYMBOL_FILLING_IOC) == SYMBOL_FILLING_IOC)
      return ORDER_FILLING_IOC;
   return ORDER_FILLING_RETURN;
}

//+------------------------------------------------------------------+
//| نقطه شروع اسکریپت                                                 |
//+------------------------------------------------------------------+
void OnStart()
{
   if(RiskPercent <= 0 || RiskPercent > 100)
   {
      Print("RiskPercent باید بین ۰ تا ۱۰۰ باشد.");
      Comment("خطا: درصد ریسک نامعتبر است.");
      return;
   }
   if(StopLossPoints <= 0)
   {
      Print("StopLossPoints باید بزرگ‌تر از صفر باشد.");
      Comment("خطا: فاصله حد ضرر نامعتبر است.");
      return;
   }

   double balance    = AccountInfoDouble(ACCOUNT_BALANCE);
   double equity     = AccountInfoDouble(ACCOUNT_EQUITY);
   double risk_money = balance * RiskPercent / 100.0;
   double lots       = CalculateLotSize(risk_money, StopLossPoints);

   if(lots <= 0)
   {
      Print("محاسبه حجم ممکن نشد — مقدار TickValue یا فاصله حد ضرر را بررسی کنید.");
      Comment("خطا: حجم معامله محاسبه نشد.");
      return;
   }

   double tick_value = SymbolInfoDouble(_Symbol, SYMBOL_TRADE_TICK_VALUE);
   double tick_size  = SymbolInfoDouble(_Symbol, SYMBOL_TRADE_TICK_SIZE);
   double point      = SymbolInfoDouble(_Symbol, SYMBOL_POINT);
   double loss_per_lot = (StopLossPoints * point / tick_size) * tick_value;
   double expected_loss = loss_per_lot * lots;
   int    digits     = (int)SymbolInfoInteger(_Symbol, SYMBOL_DIGITS);
   double ask        = SymbolInfoDouble(_Symbol, SYMBOL_ASK);
   double bid        = SymbolInfoDouble(_Symbol, SYMBOL_BID);

   double sl_price = (TradeDirection == ORDER_TYPE_BUY)
                     ? ask - StopLossPoints * point
                     : bid + StopLossPoints * point;

   string direction_text = (TradeDirection == ORDER_TYPE_BUY) ? "خرید (BUY)" : "فروش (SELL)";

   string report = StringFormat(
      "=== Risk Calculator ===\n"
      "نماد: %s\n"
      "بالانس: %.2f | اکوییتی: %.2f\n"
      "ریسک: %.2f%%  =  %.2f %s\n"
      "حد ضرر: %.0f پوینت\n"
      "جهت: %s\n"
      "حجم پیشنهادی: %.2f لات\n"
      "ضرر احتمالی در حد ضرر: %.2f %s\n"
      "قیمت حد ضرر: %s",
      _Symbol,
      balance, equity,
      RiskPercent, risk_money, AccountInfoString(ACCOUNT_CURRENCY),
      StopLossPoints,
      direction_text,
      lots,
      expected_loss, AccountInfoString(ACCOUNT_CURRENCY),
      DoubleToString(sl_price, digits));

   Print(report);
   Comment(report);

   if(!PlaceTrade)
   {
      Print("فقط محاسبه انجام شد — برای باز کردن معامله PlaceTrade را true کنید.");
      return;
   }

   //--- باز کردن معامله با حجم محاسبه‌شده
   MqlTradeRequest request;
   MqlTradeResult  result;
   ZeroMemory(request);
   ZeroMemory(result);

   request.action   = TRADE_ACTION_DEAL;
   request.symbol   = _Symbol;
   request.volume   = lots;
   request.type     = TradeDirection;
   request.price    = (TradeDirection == ORDER_TYPE_BUY) ? ask : bid;
   request.sl       = NormalizeDouble(sl_price, digits);
   request.deviation = 10;
   request.magic    = MagicNumber;
   request.comment  = TradeComment;
   request.type_time = ORDER_TIME_GTC;
   request.type_filling = GetFillingMode();

   if(!OrderSend(request, result))
   {
      Print("OrderSend ناموفق بود. کد خطا: ", GetLastError());
      Comment(report + "\n\nخطا در باز کردن معامله: " + IntegerToString(GetLastError()));
      return;
   }

   Print("معامله باز شد. تیکت: ", result.order,
         " | حجم: ", DoubleToString(lots, 2),
         " | حد ضرر: ", DoubleToString(sl_price, digits));
   Comment(report + "\n\nمعامله باز شد! تیکت: " + IntegerToString(result.order));
}
//+------------------------------------------------------------------+
