import unittest

from intake import parse_transcript


class IntakeTest(unittest.TestCase):
    def fields(self, text, service="", day="", time=""):
        draft = parse_transcript(text)
        self.assertEqual({key: draft[key] for key in ("service", "day", "time")},
                         {"service": service, "day": day, "time": time})
        return draft

    def test_hindi_late_correction(self):
        self.fields("बाल कटवाना है, गुरुवार नहीं, शुक्रवार शाम।",
                    "हेयरकट", "शुक्रवार", "शाम")

    def test_mixed_correction(self):
        self.fields("Hair spa Thursday, actually Friday evening", "हेयर स्पा", "शुक्रवार", "शाम")

    def test_no_invented_fields(self):
        self.fields("सिर्फ़ फेशियल की अपॉइंटमेंट चाहिए।", "फेशियल")

    def test_alternative_and_last_field_wins(self):
        self.fields("Monday morning for facial, actually threading Friday evening",
                    "थ्रेडिंग", "शुक्रवार", "शाम")

    def test_today_and_hindi_digits(self):
        self.fields("आज शाम ५:३० बजे बालों का रंग करवाना है", "हेयर कलर", "आज", "शाम 5:30 बजे")

    def test_english_tomorrow_and_pm(self):
        self.fields("Threading tomorrow at 5 pm", "थ्रेडिंग", "आने वाला कल", "शाम 5 बजे")

    def test_ambiguous_hindi_kal(self):
        self.fields("कल हेयरकट", "हेयरकट")

    def test_pricing_only_not_a_booking_request(self):
        self.fields("फेशियल का कितना खर्च है?")
        self.fields("What is the price of a hair spa on Friday?")

    def test_price_and_booking(self):
        self.fields("Hair spa कितना है? शुक्रवार को अपॉइंटमेंट चाहिए।", "हेयर स्पा", "शुक्रवार")

    def test_negated_values_do_not_infer(self):
        self.fields("Not threading, not Friday.", "", "", "")

    def test_negated_day_and_time_pair(self):
        self.fields("Haircut Friday evening, not Saturday morning",
                    "हेयरकट", "शुक्रवार", "शाम")
        self.fields("फेशियल शुक्रवार सुबह नहीं, शनिवार शाम",
                    "फेशियल", "शनिवार", "शाम")

    def test_negation_before_a_danda_still_withdraws_the_value(self):
        self.fields("फेशियल शुक्रवार नहीं।", "फेशियल")
        self.fields("फेशियल शुक्रवार सुबह नहीं।", "फेशियल")
        self.fields("फेशियल।मत शुक्रवार", "फेशियल")

    def test_retracted_relative_day_stays_unspecified(self):
        self.fields("Haircut Friday, not Friday, actually कल", "हेयरकट")

    def test_numeric_noise_is_not_an_hour(self):
        self.fields("मेरी उम्र 25 है, मुझे फेशियल चाहिए।", "फेशियल")

    def test_unsupported_time_not_silently_accepted(self):
        self.fields("हेयरकट शुक्रवार २५:९० बजे", "हेयरकट", "शुक्रवार")

    def test_dotted_minutes_with_a_time_cue(self):
        self.fields("Haircut at 5.30 pm", "हेयरकट", "", "शाम 5:30 बजे")
        self.fields("Book haircut 4.15 pm", "हेयरकट", "", "शाम 4:15 बजे")
        self.fields("शाम 5.30 बजे हेयरकट", "हेयरकट", "", "शाम 5:30 बजे")
        self.fields("haircut शाम ५.३० बजे", "हेयरकट", "", "शाम 5:30 बजे")

    def test_dotted_numbers_without_a_time_cue_are_not_times(self):
        self.fields("version 1.20 haircut", "हेयरकट")
        self.fields("हेयरकट 4.5 स्टार रेटिंग", "हेयरकट")
        self.fields("haircut 5.30.2026", "हेयरकट")

    def test_dotted_minutes_before_a_sentence_period(self):
        self.fields("Haircut at 5.30.", "हेयरकट", "", "5:30 बजे")
        self.fields("haircut शाम 5.30. Thanks", "हेयरकट", "", "शाम 5:30 बजे")

    def test_malformed_dotted_time_does_not_keep_the_hour(self):
        self.fields("haircut at 5.305", "हेयरकट")
        self.fields("haircut at 5.30.2026", "हेयरकट")

    def test_invalid_dotted_times_are_not_silently_accepted(self):
        self.fields("book haircut 10.75 pm", "हेयरकट")
        # 13 pm does not exist; the hour must not leak through as "13 बजे".
        self.fields("haircut at 13.30 pm", "हेयरकट")

    def test_tomorrow_spelled_out(self):
        self.fields("आने वाले कल सुबह हेयर स्पा", "हेयर स्पा", "आने वाला कल", "सुबह")

    def test_unknown_or_blank_is_blank(self):
        self.fields("नमस्ते")
        self.fields("")

    def test_named_day_literals_bounded(self):
        self.fields("Fridayish facial", "फेशियल")


if __name__ == "__main__":
    unittest.main()
