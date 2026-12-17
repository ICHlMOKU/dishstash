import 'package:dishstash/util/ingredients.dart';
import 'package:dishstash/util/units.dart';
import 'package:flutter_test/flutter_test.dart';

// Lines from the lasagne and the chicken ham (18 Dec). Neither the servings buttons nor Units changed them: the
// app only read amounts written with western digits and English unit words.
void main() {
  test('the servings buttons change Persian and Arabic amounts, in their own digits', () {
    expect(scaleIngredient('۸۰۰ گرم گوشت گوساله', 0.5), '۴۰۰ گرم گوشت گوساله');
    expect(scaleIngredient('۲.۵ پیمانه پیاز نگینی', 0.5), '۱.۲۵ پیمانه پیاز نگینی');
    expect(scaleIngredient('۲۰ تا ۳۰ گرم شکر', 2), '۴۰ تا ۶۰ گرم شکر');
    expect(scaleIngredient('۳ برگ بو', 2), '۶ برگ بو');
    expect(scaleIngredient('۲ تکه سینه مرغ', 1.5), '۳ تکه سینه مرغ');
    expect(scaleIngredient('کره ۲۰ گرم', 2), 'کره ۴۰ گرم', reason: 'the amount after the name, as captions write it');
    expect(scaleIngredient('پاپریکا: ۱ قاشق چای‌خوری', 2), 'پاپریکا: ۲ قاشق چای‌خوری');
    expect(scaleIngredient('۳۵۰گرم چرخ کرده', 2), '۷۰۰ گرم چرخ کرده');
    expect(scaleIngredient('٢ كوب عدس أحمر', 1.5), '٣ كوب عدس أحمر', reason: 'Arabic digits stay Arabic');
    expect(scaleIngredient('800 گرم گوشت', 0.5), '400 گرم گوشت', reason: 'western digits stay western');
    expect(scaleIngredient('جعفری', 2), 'جعفری');
    expect(scaleIngredient('ادویه: پاپریکا ۱ ق‌چ+نمک ۱ ق‌چ', 2), 'ادویه: پاپریکا ۱ ق‌چ+نمک ۱ ق‌چ',
        reason: 'two amounts in one line: changing one would be wrong, so neither changes');
    expect(scaleIngredient('۸۰۰ گرم گوشت گوساله', 1), '۸۰۰ گرم گوشت گوساله');
  });

  test('Units: metric and US for Persian lines, written back in Persian', () {
    String metric(String line, {double factor = 1, double? grams}) =>
        showIngredient(line, factor: factor, units: Units.metric, grams: grams);
    String us(String line) => showIngredient(line, units: Units.us);

    // the chicken ham's brine, as Armin saw it on 18 Dec, in ounces
    expect(us('۸۰۰ گرم آب'), '۲۷ اونس آب');
    expect(us('۵۰ گرم نمک'), '۱.۷۵ اونس نمک');
    expect(us('۲۰ تا ۳۰ گرم شکر'), '۰.۷ تا ۱ اونس شکر');
    expect(us('۱ قاشق غذاخوری سرکه سفید'), '۰.۵ اونس سرکه سفید');
    expect(us('۱ قاشق چای‌خوری پاپریکا'), '۰.۱ اونس پاپریکا');
    expect(us('۸۰۰ گرم گوشت گوساله'), '۱.۷۵ پوند گوشت گوساله');
    expect(us('۲۰ گرم کره'), '۰.۷ اونس کره');
    expect(us('کره ۲۰ گرم'), 'کره ۰.۷ اونس');
    expect(us('۱ پیمانه شیر'), '۸ اونس شیر');
    expect(us('۱ قاشق چای‌خوری گل محمدی'), '۱ قاشق چای‌خوری گل محمدی', reason: "can't be weighed: stays");

    expect(metric('۳ قاشق غذاخوری رب گوجه'), '۴۹ گرم رب گوجه');
    expect(metric('۱ قاشق چای‌خوری نمک'), '۶ گرم نمک');
    expect(metric('۱ قاشق غذاخوری سرکه سفید'), '۱۵ میلی‌لیتر سرکه سفید');
    expect(metric('۲ قاشق غذاخوری روغن زیتون'), '۳۰ میلی‌لیتر روغن زیتون');
    expect(metric('۱ قاشق چای‌خوری گل محمدی'), '۱ قاشق چای‌خوری گل محمدی', reason: "a spoon of what the table can't weigh");
    expect(metric('۱ قاشق چای‌خوری ارگانو'), '۱ گرم ارگانو');
    expect(metric('۲ قاشق چای‌خوری پاپریکا'), '۴.۵ گرم پاپریکا');
    expect(metric('۲.۵ پیمانه پیاز نگینی'), '۵۹۰ میلی‌لیتر پیاز نگینی');
    expect(metric('۲.۵ پیمانه پیاز نگینی', grams: 400), '۴۰۰ گرم پیاز نگینی', reason: 'weighed by the nutrition estimate');
    expect(metric('۸۰۰ گرم گوشت گوساله', factor: 0.5), '۴۰۰ گرم گوشت گوساله', reason: 'already metric: only scaled');
    expect(showIngredient('۴ حبه سیر خرد شده', factor: 2, units: Units.us), '۸ حبه سیر خرد شده');
  });

  test('oven temperatures in Persian steps', () {
    expect(showTemperatures('مرغ را با دمای ۱۸۰ درجه ۳۰ دقیقه بپزید.', Units.us),
        'مرغ را با دمای ۳۵۰ درجه فارنهایت ۳۰ دقیقه بپزید.');
    expect(showTemperatures('با دمای ۳۵۰ درجه فارنهایت بپزید.', Units.metric), 'با دمای ۱۷۵ درجه سانتی‌گراد بپزید.');
    expect(showTemperatures('با دمای ۱۸۰ درجه بپزید.', Units.metric), 'با دمای ۱۸۰ درجه بپزید.');
    expect(showTemperatures('با دمای ۱۸۰ درجه بپزید.', Units.asWritten), 'با دمای ۱۸۰ درجه بپزید.');
  });
}
