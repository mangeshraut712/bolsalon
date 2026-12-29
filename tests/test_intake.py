import unittest

from intake import parse_transcript


class IntakeTest(unittest.TestCase):
    def fields(self, text, service="", day="", time=""):
        draft = parse_transcript(text)
        self.assertEqual({key: draft[key] for key in ("service", "day", "time")},
                         {"service": service, "day": day, "time": time})
        return draft

    def test_service_retraction_after_a_complete_slot(self):
        for words in ("not a haircut", "not haircut", "not the haircut"):
            with self.subTest(words=words):
                self.fields("Haircut Friday 5 pm, " + words, "", "शुक्रवार", "शाम 5 बजे")
        self.fields("Haircut Friday 5 pm, not a haircut on Monday", "हेयरकट", "शुक्रवार", "शाम 5 बजे")

    def test_rejected_option_does_not_hide_an_alternative(self):
        for rejection in ("not facial Friday evening", "instead of a facial Friday evening",
                          "no facial Friday evening", ", facial Friday evening nahi"):
            with self.subTest(rejection=rejection):
                self.fields(f"Haircut Monday morning ({rejection}) or threading Saturday afternoon")
                self.fields(f"Haircut Monday morning ({rejection}) or haircut Saturday morning",
                            "हेयरकट", "", "सुबह")

    def test_retract_matching_service_and_partial_slot(self):
        self.fields("Haircut Friday, not haircut Friday")
        self.fields("Haircut 5 pm, not haircut 5 pm")
        self.fields("Friday haircut, not haircut Friday")
        self.fields("Haircut Friday, not haircut Saturday", "हेयरकट", "शुक्रवार")
        self.fields("Haircut Friday, not haircut Friday evening", "हेयरकट", "शुक्रवार")
        self.fields("Friday haircut evening, not Friday haircut",
                    "हेयरकट", "शुक्रवार", "शाम")

    def test_withdraw_either_complete_alternative(self):
        first = "Haircut Monday morning"
        second = "Facial Friday evening"
        options = f"{first} or {second}"
        self.fields(options + ", not haircut Monday morning", "फेशियल", "शुक्रवार", "शाम")
        self.fields(options + ", not facial Friday evening", "हेयरकट", "सोमवार", "सुबह")
        self.fields(options + ", not threading Saturday afternoon")
        self.fields(options + ", not haircut Monday morning, not facial Friday evening")

    def test_withdrawing_an_option_before_a_service_with_an_article(self):
        for article in ("a", "the"):
            with self.subTest(article=article):
                options = f"A haircut on Monday morning or {article} facial on Friday evening"
                self.fields(options + ", not a haircut on Monday morning", "फेशियल", "शुक्रवार", "शाम")
                self.fields(options + ", not the facial on Friday evening", "हेयरकट", "सोमवार", "सुबह")
                self.fields(options + ", not threading Saturday afternoon")

    def test_withdrawing_middle_choice_keeps_the_other_two_as_alternatives(self):
        start = "Haircut Monday morning or facial Friday evening or "
        self.fields(start + "threading Saturday afternoon, not facial Friday evening")
        self.fields(start + "haircut Saturday morning, not facial Friday evening",
                    "हेयरकट", "", "सुबह")

    def test_withdrawing_last_choice_before_another_alternative(self):
        start = "Haircut Monday morning or facial Friday evening, not facial Friday evening, or "
        self.fields(start + "haircut Saturday morning", "हेयरकट", "", "सुबह")
        self.fields(start + "threading Saturday afternoon")

    def test_withdrawing_adjacent_choices_before_a_new_option(self):
        choices = "Haircut Monday morning or facial Friday evening or threading Saturday afternoon"
        for first, second in (("facial Friday evening", "threading Saturday afternoon"),
                              ("threading Saturday afternoon", "facial Friday evening")):
            self.fields(f"{choices}, not {first}, not {second}, or haircut Friday morning",
                        "हेयरकट", "", "सुबह")

    def test_partial_slot_does_not_import_the_rejected_service(self):
        for option in ("Friday a facial", "a facial on Friday", "Friday haircut", "haircut Friday"):
            with self.subTest(option=option):
                self.fields("Haircut Monday morning, not " + option, "हेयरकट", "सोमवार", "सुबह")
        self.fields("Haircut, not haircut")
        self.fields("Haircut Monday morning, not Monday facial morning", "हेयरकट", "सोमवार", "सुबह")

    def test_no_rejects_a_service_with_its_own_slot(self):
        self.fields("Haircut Monday morning, no facial Friday evening",
                    "हेयरकट", "सोमवार", "सुबह")
        self.fields("Haircut Monday morning, no, facial Friday evening",
                    "फेशियल", "शुक्रवार", "शाम")
        self.fields("Haircut Monday morning, no haircut Monday morning")
        self.fields("Haircut Monday morning, no facial, actually threading Saturday afternoon",
                    "थ्रेडिंग", "शनिवार", "दोपहर")

    def test_hindi_rejection_after_a_complete_second_option(self):
        self.fields("हेयरकट सोमवार सुबह, फेशियल शुक्रवार शाम नहीं",
                    "हेयरकट", "सोमवार", "सुबह")
        self.fields("हेयरकट सोमवार सुबह, शाम शुक्रवार फेशियल nahin",
                    "हेयरकट", "सोमवार", "सुबह")
        self.fields("हेयरकट सोमवार सुबह, सोमवार सुबह हेयरकट नहीं")
        self.fields("हेयरकट सोमवार सुबह, फेशियल शुक्रवार शाम",
                    "फेशियल", "शुक्रवार", "शाम")
        self.fields("हेयरकट शुक्रवार शाम नहीं", "हेयरकट")

    def test_complete_options_with_pauses(self):
        self.fields("Haircut, Monday morning, not facial, Friday evening",
                    "हेयरकट", "सोमवार", "सुबह")
        self.fields("Haircut Monday morning instead of Friday,facial,evening",
                    "हेयरकट", "सोमवार", "सुबह")
        self.fields("Haircut Monday morning, not haircut, Monday, morning")

    def test_withdrawal_of_the_same_complete_appointment(self):
        self.fields("Haircut Monday morning, not haircut Monday morning")
        self.fields("Haircut Friday 5 pm, not 5 pm Friday haircut")
        self.fields("Haircut Friday 5 pm, not facial Friday 5 pm", "हेयरकट", "शुक्रवार", "शाम 5 बजे")

    def test_repeated_rejections_refer_to_the_requested_appointment(self):
        start = "Haircut Monday morning, not facial Friday evening"
        self.fields(start + ", not threading Saturday afternoon", "हेयरकट", "सोमवार", "सुबह")
        self.fields(start + ", not haircut Monday morning")
        self.fields(start + ", actually threading Saturday afternoon", "थ्रेडिंग", "शनिवार", "दोपहर")

    def test_service_after_replaced_slot(self):
        for rejected in ("Friday haircut", "haircut Friday", "Friday evening a facial", "6 pm Friday facial", "on Friday the facial"):
            self.fields("Haircut Monday morning instead of " + rejected, "हेयरकट", "सोमवार", "सुबह")
        self.fields("Monday morning instead of Friday facial", "फेशियल", "सोमवार", "सुबह")
        self.fields("Haircut Monday morning instead of Friday, actually facial", "फेशियल", "सोमवार", "सुबह")

    def test_complete_rejected_request_cannot_replace_part_of_the_preferred_one(self):
        for rejected in ("a facial on Friday evening", "Friday evening facial",
                         "a facial at 6 pm on Friday", "Friday facial at 6 pm"):
            for link in ("instead of", ", not"):
                with self.subTest(rejected=rejected, link=link):
                    self.fields(f"Haircut Monday morning {link} {rejected}", "हेयरकट", "सोमवार", "सुबह")
        self.fields("Haircut Monday morning instead of a haircut Friday evening",
                    "हेयरकट", "सोमवार", "सुबह")
        self.fields("Haircut Monday morning instead of a facial Friday evening, actually Saturday",
                    "हेयरकट", "शनिवार", "सुबह")

    def test_instead_of_discards_the_replaced_option(self):
        for text, service, day, time in (
            ("Haircut instead of a facial Friday", "हेयरकट", "शुक्रवार", ""),
            ("Haircut Monday morning instead of Friday evening", "हेयरकट", "सोमवार", "सुबह"),
            ("Haircut Monday morning instead of 6 pm Friday", "हेयरकट", "सोमवार", "सुबह"),
            ("Haircut Friday 6 pm instead of 5 pm", "हेयरकट", "शुक्रवार", "शाम 6 बजे"),
            ("Instead of the haircut, facial Saturday", "फेशियल", "शनिवार", ""),
            ("Haircut Friday instead of the facial on Saturday", "हेयरकट", "शुक्रवार", ""),
            ("Haircut Friday 5 pm instead of a facial 6 pm on Monday", "हेयरकट", "शुक्रवार", "शाम 5 बजे"),
            ("Haircut Friday instead of a facial Friday", "हेयरकट", "शुक्रवार", ""),
            ("Haircut Monday, Friday instead", "हेयरकट", "शुक्रवार", ""),
        ):
            with self.subTest(text=text):
                self.fields(text, service, day, time)

    def test_hindi_late_correction(self):
        self.fields("बाल कटवाना है, गुरुवार नहीं, शुक्रवार शाम।",
                    "हेयरकट", "शुक्रवार", "शाम")

    def test_rejected_service_cannot_replace_the_requested_one(self):
        for rejection in ("not a facial", "NOT THE FACIAL", "no facial", "not   a   फेशियल"):
            with self.subTest(rejection=rejection):
                self.fields("Haircut Friday 5 pm, " + rejection, "हेयरकट", "शुक्रवार", "शाम 5 बजे")

    def test_distinct_service_choices_need_clarification(self):
        for choice in ("Haircut or facial", "Haircut, or a facial", "हेयरकट या फेशियल",
                       "haircut ya threading ya haircut"):
            with self.subTest(choice=choice):
                self.fields(choice + " Friday evening", "", "शुक्रवार", "शाम")
        self.fields("Haircut Friday or facial Saturday")
        self.fields("Haircut on Friday or a facial on Saturday")
        self.fields("Haircut Friday or the facial Saturday")
        self.fields("Haircut on Friday or a facial Friday", "", "शुक्रवार")
        self.fields("Haircut Friday, actually a facial Saturday", "फेशियल", "शनिवार")
        self.fields("Haircut or हेयरकट Friday", "हेयरकट", "शुक्रवार")
        self.fields("Haircut or facial, actually threading Friday", "थ्रेडिंग", "शुक्रवार")
        self.fields("Haircut or facial, no facial Friday", "हेयरकट", "शुक्रवार")

    def test_service_rejection_is_local_to_the_named_service(self):
        self.fields("Hair spa, not a hair spa, Friday evening", "", "शुक्रवार", "शाम")
        self.fields("Not a haircut, Friday evening", "", "शुक्रवार", "शाम")
        self.fields("No, a haircut Friday evening", "हेयरकट", "शुक्रवार", "शाम")
        self.fields("Not a facial, threading Friday evening", "थ्रेडिंग", "शुक्रवार", "शाम")
        self.fields("Let me know the facial price, book a haircut", "हेयरकट")

    def test_rejected_slot_with_a_preposition(self):
        self.fields("Haircut Monday morning, not on Friday evening",
                    "हेयरकट", "सोमवार", "सुबह")
        self.fields("Haircut Friday afternoon, not in the morning",
                    "हेयरकट", "शुक्रवार", "दोपहर")
        self.fields("Haircut Monday morning, not on Monday morning", "हेयरकट")
        self.fields("Haircut Friday at 5 pm, not on Friday", "हेयरकट", "", "शाम 5 बजे")
        self.fields("Not on Monday, haircut on Friday at 5 pm",
                    "हेयरकट", "शुक्रवार", "शाम 5 बजे")

    def test_mixed_correction(self):
        self.fields("Hair spa Thursday, actually Friday evening", "हेयर स्पा", "शुक्रवार", "शाम")

    def test_no_invented_fields(self):
        self.fields("सिर्फ़ फेशियल की अपॉइंटमेंट चाहिए।", "फेशियल")

    def test_alternative_and_last_field_wins(self):
        self.fields("Monday morning for facial, actually threading Friday evening",
                    "थ्रेडिंग", "शुक्रवार", "शाम")

    def test_day_alternatives_keep_the_shared_time(self):
        self.fields("Haircut Friday or Saturday at 5 pm", "हेयरकट", "", "शाम 5 बजे")
        self.fields("हेयरकट शुक्रवार या शनिवार शाम", "हेयरकट", "", "शाम")
        self.fields("Facial Monday or Tuesday or Friday", "फेशियल")
        self.fields("Haircut Friday or शुक्रवार at 5 pm", "हेयरकट", "शुक्रवार", "शाम 5 बजे")

    def test_time_alternatives_keep_the_day(self):
        self.fields("Haircut Friday at 5 pm or 6 pm", "हेयरकट", "शुक्रवार")
        self.fields("फेशियल सोमवार को सुबह या शाम", "फेशियल", "सोमवार")

    def test_clock_alternatives_can_share_one_suffix(self):
        for choice in ("5 or 6 pm", "५ या ६ बजे", "5 ya 6 baje", "5.30 or 6.30 pm",
                       "4 or 5 or 5 pm", "5 pm or 6", "५ बजे या ६", "5 pm or 5 or 6"):
            with self.subTest(choice=choice):
                self.fields("Haircut Friday " + choice, "हेयरकट", "शुक्रवार")
        self.fields("Haircut Friday 5 or 5 pm", "हेयरकट", "शुक्रवार", "शाम 5 बजे")
        self.fields("Haircut Friday 5 or 6 pm, actually 7 pm", "हेयरकट", "शुक्रवार", "शाम 7 बजे")
        self.fields("Haircut Friday 5 or 6 people at 7 pm", "हेयरकट", "शुक्रवार", "शाम 7 बजे")
        self.fields("Haircut Friday 5 or 6 people", "हेयरकट", "शुक्रवार")

    def test_zero_padded_clocks_keep_their_own_reading(self):
        for choice in ("06:00 or 6 pm", "6 pm or 06:00", "०६:३० या ६:३० pm", "6:30 p.m. ya 06:30"):
            with self.subTest(choice=choice):
                self.fields("Haircut Friday " + choice, "हेयरकट", "शुक्रवार")
        self.fields("Haircut Friday 06:00 or 06:00", "हेयरकट", "शुक्रवार", "6:00 बजे")
        self.fields("Haircut Friday 6:30 or 6:30 pm", "हेयरकट", "शुक्रवार", "शाम 6:30 बजे")

    def test_at_cued_clocks_keep_their_24_hour_reading(self):
        for clock, equivalent, first, second in (
            ("at 17", "5 pm", "17 बजे", "शाम 5 बजे"),
            ("at 17.30", "5.30 pm", "17:30 बजे", "शाम 5:30 बजे"),
            ("at ००", "12 am", "0 बजे", "रात 12 बजे"),
        ):
            with self.subTest(clock=clock):
                self.fields(f"Haircut Friday {clock} or {equivalent}", "हेयरकट", "शुक्रवार", first)
                self.fields(f"Haircut Friday {equivalent} or {clock}", "हेयरकट", "शुक्रवार", second)
        for choice in ("at 05 or 5 pm", "at ०५.३० या ५:३० pm"):
            self.fields("Haircut Friday " + choice, "हेयरकट", "शुक्रवार")
        self.fields("Haircut Friday at 5 or 5 pm", "हेयरकट", "शुक्रवार", "शाम 5 बजे")

    def test_a_comma_does_not_break_shared_clock_alternatives(self):
        for choice in ("5, or 6 pm", "5 pm, or 6", "५, या ६ बजे", "5 baje, ya 6"):
            with self.subTest(choice=choice):
                self.fields("Haircut Friday " + choice, "हेयरकट", "शुक्रवार")
        self.fields("Haircut Friday 5, or 5 pm", "हेयरकट", "शुक्रवार", "शाम 5 बजे")
        self.fields("Haircut Friday 5 pm, or 6 people", "हेयरकट", "शुक्रवार", "शाम 5 बजे")
        self.fields("Haircut Friday 5, or 6 pm, actually 7 pm", "हेयरकट", "शुक्रवार", "शाम 7 बजे")

    def test_only_the_original_clock_owns_a_trailing_stop(self):
        for choice in ("25 or 5 pm.", "0 or 5 am.", "5 pm. or 25", "6 or 5 p.m."):
            with self.subTest(choice=choice):
                self.fields("Haircut Friday " + choice, "हेयरकट", "शुक्रवार")
        self.fields("Haircut Friday 5 or 5 pm.", "हेयरकट", "शुक्रवार", "शाम 5 बजे")

    def test_shared_suffix_excludes_party_sizes_and_uncued_decimals(self):
        for count in ("6 people", "6 customers", "६ लोगों के लिए"):
            with self.subTest(count=count):
                self.fields("Haircut Friday 5 pm or " + count, "हेयरकट", "शुक्रवार", "शाम 5 बजे")
        self.fields("Haircut Friday 1.2 or 6 pm", "हेयरकट", "शुक्रवार", "शाम 6 बजे")

    def test_alternative_slots_only_keep_matching_fields(self):
        self.fields("Haircut Friday morning or Saturday evening", "हेयरकट")
        self.fields("हेयरकट सोमवार सुबह या मंगलवार सुबह", "हेयरकट", "", "सुबह")
        self.fields("Haircut Friday morning or Friday evening", "हेयरकट", "शुक्रवार")

    def test_time_first_alternative_slots(self):
        self.fields("Haircut 5 pm Friday or 6 pm Saturday", "हेयरकट")
        self.fields("Haircut 5 pm on Friday or 6 pm on Saturday", "हेयरकट")
        self.fields("हेयरकट सुबह सोमवार या शाम मंगलवार", "हेयरकट")
        self.fields("Haircut 5 pm Friday or 5 pm Saturday", "हेयरकट", "", "शाम 5 बजे")
        self.fields("Haircut 5 pm Friday or Friday at 6 pm", "हेयरकट", "शुक्रवार")
        self.fields("Haircut Friday at 5 pm or 6 pm Saturday", "हेयरकट")

    def test_time_first_corrections_still_win(self):
        self.fields("Haircut 5 pm Friday or 6 pm Saturday, actually 7 pm Monday",
                    "हेयरकट", "सोमवार", "शाम 7 बजे")
        self.fields("Haircut Friday morning Saturday evening", "हेयरकट", "शनिवार", "शाम")

    def test_alternatives_with_particles(self):
        for text in ("Haircut on Friday or on Saturday evening",
                     "हेयरकट शुक्रवार को या शनिवार को शाम",
                     "हेयरकट शुक्रवार को, या शनिवार को शाम",
                     "Haircut shukravar ko ya shanivar ko shaam",
                     "Haircut shukravar ya shanivar shaam"):
            with self.subTest(text=text):
                self.fields(text, "हेयरकट", "", "शाम")
        self.fields("हेयरकट सोमवार को सुबह या शाम को", "हेयरकट", "सोमवार")
        self.fields("Haircut 5 pm on Friday or on Saturday", "हेयरकट", "", "शाम 5 बजे")

    def test_comma_inside_alternative_slot(self):
        self.fields("Haircut Friday, morning or Saturday, evening", "हेयरकट")
        self.fields("Haircut 5 pm, Friday or 6 pm, Saturday", "हेयरकट")
        self.fields("Haircut on Friday, at 5 pm or on Saturday, at 5 pm",
                    "हेयरकट", "", "शाम 5 बजे")
        self.fields("Haircut Friday morning, actually Saturday evening",
                    "हेयरकट", "शनिवार", "शाम")

    def test_complete_slot_after_alternative_replaces_both_fields(self):
        for text in ("Haircut Friday at 5 pm or 6 pm, Saturday at 7 pm",
                     "Haircut Friday 5 pm or 6 pm Saturday 7 pm",
                     "Haircut 5 pm Friday or Saturday, 7 pm on Saturday"):
            with self.subTest(text=text):
                self.fields(text, "हेयरकट", "शनिवार", "शाम 7 बजे")
        self.fields("हेयरकट शुक्रवार सुबह या शाम, शनिवार को सुबह",
                    "हेयरकट", "शनिवार", "सुबह")

    def test_explicit_choices_with_a_shared_field_are_not_corrections(self):
        self.fields("Haircut Friday at 5 pm or 6 pm Saturday", "हेयरकट")
        self.fields("Haircut Friday 5 pm or 6 pm Saturday or 7 pm Monday", "हेयरकट")
        self.fields("Haircut Friday at 5 pm or 6 pm, not Saturday at 7 pm",
                    "हेयरकट", "शुक्रवार")

    def test_clock_before_day_with_trailing_period_is_one_choice(self):
        for text in ("Haircut 5 pm Friday or 6 pm Saturday evening",
                     "Haircut Friday at 5 pm or 6 pm on Saturday evening",
                     "Haircut 5 pm Friday evening or 6 pm Saturday evening",
                     "Haircut 5 pm Friday or 6 pm Saturday evening or 7 pm Monday",
                     "हेयरकट शुक्रवार शाम ५ बजे या शाम ६ बजे शनिवार शाम"):
            with self.subTest(text=text):
                self.fields(text, "हेयरकट")
        self.fields("Haircut 5 pm Friday or 5 pm on Saturday evening", "हेयरकट", "", "शाम 5 बजे")
        self.fields("Haircut 5 pm Friday or 6 pm Friday evening", "हेयरकट", "शुक्रवार")
        self.fields("Haircut 5 pm Friday or 5 pm Friday morning", "हेयरकट", "शुक्रवार")

    def test_day_first_clock_with_trailing_period_stays_one_choice(self):
        for text in ("Haircut Friday 5 pm or Saturday 6 pm evening",
                     "Haircut Friday 5 pm morning or Saturday 6 pm",
                     "हेयरकट शुक्रवार ५ बजे शाम या शनिवार ६ बजे शाम"):
            with self.subTest(text=text):
                self.fields(text, "हेयरकट")
        self.fields("Haircut Friday 5 pm or Saturday at 5 evening", "हेयरकट", "", "शाम 5 बजे")
        self.fields("Haircut Friday 17:30 evening", "हेयरकट", "शुक्रवार", "17:30 बजे")
        self.fields("Haircut Friday 5 pm morning", "हेयरकट", "शुक्रवार")

    def test_midnight_is_night_in_both_clock_orders(self):
        for slot in ("Friday 12:30 am", "Friday night 12:30 am",
                     "Friday 12:30 a.m. night", "12:30 am Friday night",
                     "शुक्रवार १२:३० am रात"):
            with self.subTest(slot=slot):
                self.fields("Haircut " + slot, "हेयरकट", "शुक्रवार", "रात 12:30 बजे")
        self.fields("Haircut Friday 12:30 pm", "हेयरकट", "शुक्रवार", "दोपहर 12:30 बजे")
        for slot in ("12:30 pm night", "night 12:30 pm", "12:30 am morning", "morning 12:30 am"):
            with self.subTest(slot=slot):
                self.fields("Haircut Friday " + slot, "हेयरकट", "शुक्रवार")
        self.fields("Haircut Friday 11:30 am", "हेयरकट", "शुक्रवार", "सुबह 11:30 बजे")

    def test_adjacent_period_preserves_rejections_and_corrections(self):
        self.fields("Haircut Friday 5 pm, not Saturday 6 pm evening",
                    "हेयरकट", "शुक्रवार", "शाम 5 बजे")
        self.fields("हेयरकट शुक्रवार ५ बजे शाम नहीं", "हेयरकट")
        self.fields("Haircut Friday 5 pm, actually morning", "हेयरकट", "शुक्रवार", "सुबह")
        self.fields("Haircut Friday 5 pm or morning", "हेयरकट", "शुक्रवार")

    def test_trailing_period_qualifies_unlabeled_clocks(self):
        for text in ("Haircut at 5 Friday evening", "हेयरकट ५ बजे शुक्रवार शाम",
                     "Haircut 5 baje shukravar shaam"):
            with self.subTest(text=text):
                self.fields(text, "हेयरकट", "शुक्रवार", "शाम 5 बजे")
        self.fields("Haircut at 5.30 Friday evening", "हेयरकट", "शुक्रवार", "शाम 5:30 बजे")
        self.fields("Haircut 5 pm Friday or at 5 Saturday evening", "हेयरकट", "", "शाम 5 बजे")
        self.fields("Haircut at 5 Friday morning or at 5 Friday evening", "हेयरकट", "शुक्रवार")

    def test_trailing_period_preserves_compatible_24_hour_times(self):
        for clock, period in (("0:30", "night"), ("13:15", "afternoon"),
                              ("17:30", "evening"), ("21:00", "night")):
            with self.subTest(clock=clock):
                self.fields(f"Haircut {clock} Friday {period}", "हेयरकट", "शुक्रवार", clock + " बजे")
        self.fields("हेयरकट १७ बजे शुक्रवार शाम", "हेयरकट", "शुक्रवार", "17 बजे")
        self.fields("Haircut 17:30 Friday or 17:30 Saturday evening", "हेयरकट", "", "17:30 बजे")
        self.fields("Haircut 17:30 Friday morning", "हेयरकट", "शुक्रवार")
        self.fields("Haircut 5 am Friday evening", "हेयरकट", "शुक्रवार")

    def test_contradictory_night_cue_cannot_retract_an_evening_slot(self):
        for clock in ("night 9 am", "9 am night", "रात ९ a.m."):
            with self.subTest(clock=clock):
                self.fields("Friday 21:00, not Friday " + clock, "", "शुक्रवार", "21:00 बजे")
                self.fields("Friday 21:00 or Saturday " + clock)
        self.fields("Friday 21:00, not Friday night 9 pm")
        self.fields("Friday night 1 am", "", "शुक्रवार", "रात 1 बजे")

    def test_compatible_pm_dayparts_keep_the_spoken_label_and_clock_identity(self):
        for spoken, hour, label in (("evening", 9, "शाम"), ("दोपहर", 5, "दोपहर"),
                                    ("raat", 8, "रात")):
            clock = f"{hour}:15 pm"
            for slot in (f"Friday {spoken} {clock}", f"Friday {clock} {spoken}",
                         f"{clock} Friday {spoken}"):
                with self.subTest(slot=slot):
                    expected = f"{label} {hour}:15 बजे"
                    self.fields(slot, "", "शुक्रवार", expected)
                    self.fields(f"{slot} or Saturday {clock}", "", "", expected)
                    self.fields(f"{slot}, not Friday {hour + 12}:15")
                    self.fields(f"{slot}, not Friday {hour}:15 am", "", "शुक्रवार", expected)

    def test_24_hour_dayparts_match_their_spoken_pm_equivalents(self):
        for label, hour in (("evening", 9), ("दोपहर", 5), ("raat", 8)):
            first = f"Friday {label} {hour}:30 pm"
            later = f"{hour + 12}:30"
            for other in (f"Friday {later} {label}", f"{later} Friday {label}",
                          f"Friday {label} {later}"):
                with self.subTest(other=other):
                    self.fields(f"{first}, not {other}")
                    self.fields(f"{other} or Saturday {hour}:30 pm", "", "", later + " बजे")
        for slot in ("13:30 night", "00:30 afternoon", "21:30 morning",
                     "night 13:30", "afternoon 00:30", "morning 21:30"):
            self.fields(f"Friday {slot}", "", "शुक्रवार")

    def test_ambiguous_night_does_not_assume_an_afternoon_time(self):
        for h in (4, 5, 6):
            with self.subTest(hour=h):
                slot = f"शुक्रवार रात {h} बजे"
                for clock in (f"{h} pm", f"{h + 12}:00", f"{h} am"):
                    self.fields(f"{slot} या शनिवार {clock}")
                    self.fields(f"{slot}, शुक्रवार {clock} नहीं", "", "शुक्रवार", f"रात {h} बजे")
                self.fields(f"{slot}, not {slot}")
                self.fields(f"Friday night {h} pm", "", "शुक्रवार")
                self.fields(f"Friday {h + 12}:00 night", "", "शुक्रवार")
        self.fields("Friday night 7 pm, not Friday 19:00")

    def test_early_night_readings_preserve_the_meridiem(self):
        for slot in ("Friday night 1:30 am", "Friday 1:30 am night",
                     "1:30 am Friday night", "शुक्रवार १:३० a.m. रात"):
            with self.subTest(slot=slot):
                self.fields(slot, "", "शुक्रवार", "रात 1:30 बजे")
                self.fields("Friday 1:30 am, not " + slot)
                self.fields("Saturday 1:30 am or " + slot, "", "", "सुबह 1:30 बजे")
        for slot in ("night 1 pm", "1 pm night", "रात १ p.m."):
            with self.subTest(slot=slot):
                self.fields("Friday night 1 am, not Friday " + slot, "", "शुक्रवार", "रात 1 बजे")
                self.fields("Friday night 1 am or Saturday " + slot)
        self.fields("Friday morning 1 am night", "", "शुक्रवार")
        self.fields("Friday night 1 am, not Friday 1 pm", "", "शुक्रवार", "रात 1 बजे")

    def test_equivalent_clocks_withdraw_the_same_appointment(self):
        for text in ("Friday 5 pm, not Friday 17:00 evening",
                     "17:30 Friday, Friday 5:30 pm evening nahi",
                     "शुक्रवार रात १२ बजे, ००:०० शुक्रवार रात नहीं"):
            with self.subTest(text=text):
                self.fields("Haircut " + text, "हेयरकट")
        self.fields("Haircut Friday 5 pm, not 5:00 pm", "हेयरकट", "शुक्रवार")

    def test_equivalent_choices_keep_the_first_clock_format(self):
        self.fields("Haircut Friday 17:30 or Saturday 5:30 pm evening", "हेयरकट", "", "17:30 बजे")
        self.fields("Haircut Friday 5 pm or 17:00 Saturday evening", "हेयरकट", "", "शाम 5 बजे")
        self.fields("Haircut Friday 5 pm, actually Saturday 17:00 evening",
                    "हेयरकट", "शनिवार", "17:00 बजे")

    def test_different_or_unqualified_clocks_do_not_retract_a_slot(self):
        for rejected in ("Friday 5 am", "Friday 17:01 evening", "Friday at 5", "Saturday 17:00 evening"):
            with self.subTest(rejected=rejected):
                self.fields("Haircut Friday 5 pm, not " + rejected, "हेयरकट", "शुक्रवार", "शाम 5 बजे")

    def test_denied_clock_with_trailing_daypart_withdraws_both_fields(self):
        for text in ("हेयरकट ५ बजे शुक्रवार शाम नहीं।",
                     "Haircut 5 baje shukravar shaam nahi",
                     "Haircut 17:30 on Friday evening nahin",
                     "Haircut not at 5 Friday evening",
                     "Haircut Friday at 5 pm, not 5 pm Friday evening"):
            with self.subTest(text=text):
                self.fields(text, "हेयरकट")

    def test_denied_clock_with_trailing_daypart_keeps_other_slots(self):
        for text in ("Haircut 5 pm Friday 6 pm Saturday evening nahi",
                     "Haircut 5 pm Friday, 6 pm Saturday evening nahi",
                     "Haircut Friday at 5 pm, 6 pm Friday evening nahi",
                     "Haircut Friday at 5 pm, not 5 pm Saturday evening",
                     "Haircut at 6 Saturday evening nahi, Friday at 5 pm"):
            with self.subTest(text=text):
                self.fields(text, "हेयरकट", "शुक्रवार", "शाम 5 बजे")

    def test_trailing_period_does_not_swallow_a_correction(self):
        self.fields("Haircut Friday at 5 pm Saturday evening", "हेयरकट", "शनिवार", "शाम")
        self.fields("Haircut Friday 5 pm or 6 pm, actually Saturday evening",
                    "हेयरकट", "शनिवार", "शाम")
        self.fields("Haircut 5 pm Friday or 6 pm Saturday evening, actually 7 pm Monday",
                    "हेयरकट", "सोमवार", "शाम 7 बजे")

    def test_explicit_correction_after_alternatives_still_wins(self):
        self.fields("Haircut Friday or Saturday, actually Monday evening",
                    "हेयरकट", "सोमवार", "शाम")
        self.fields("Haircut Friday morning or evening, actually 5 pm",
                    "हेयरकट", "शुक्रवार", "शाम 5 बजे")

    def test_today_and_hindi_digits(self):
        self.fields("आज शाम ५:३० बजे बालों का रंग करवाना है", "हेयर कलर", "आज", "शाम 5:30 बजे")

    def test_english_tomorrow_and_pm(self):
        self.fields("Threading tomorrow at 5 pm", "थ्रेडिंग", "आने वाला कल", "शाम 5 बजे")

    def test_conflicting_meridiem_leaves_time_for_review(self):
        self.fields("Haircut Friday morning at 5 pm", "हेयरकट", "शुक्रवार")
        self.fields("हेयरकट शुक्रवार शाम को ५ a.m.", "हेयरकट", "शुक्रवार")
        self.fields("Haircut at 6 pm, actually afternoon 2 am", "हेयरकट")
        self.fields("Haircut morning 5 pm, actually 6 pm", "हेयरकट", "", "शाम 6 बजे")
        self.fields("Haircut afternoon at 12 pm", "हेयरकट", "", "दोपहर 12 बजे")
        self.fields("हेयरकट सुबह ५ am", "हेयरकट", "", "सुबह 5 बजे")

    def test_denying_an_ambiguous_time_preserves_the_day(self):
        self.fields("Haircut Friday, not Friday morning at 5 pm", "हेयरकट", "शुक्रवार")
        self.fields("हेयरकट शुक्रवार, शुक्रवार शाम को ५ a.m. नहीं", "हेयरकट", "शुक्रवार")

    def test_ambiguous_hindi_kal(self):
        self.fields("कल हेयरकट", "हेयरकट")

    def test_pricing_only_not_a_booking_request(self):
        self.fields("फेशियल का कितना खर्च है?")
        self.fields("What is the price of a hair spa on Friday?")

    def test_price_and_booking(self):
        self.fields("Hair spa कितना है? शुक्रवार को अपॉइंटमेंट चाहिए।", "हेयर स्पा", "शुक्रवार")

    def test_negated_values_do_not_infer(self):
        self.fields("Not threading, not Friday.", "", "", "")

    def test_denied_time_first_slot_does_not_replace_the_requested_day(self):
        for text in ("Haircut 5 pm Friday, not 6 pm Saturday",
                     "Haircut 5 pm Friday, not 5 pm on Saturday",
                     "Haircut 5 pm Friday, not 6 pm Friday",
                     "हेयरकट शाम ५ बजे शुक्रवार, शाम ६ बजे शनिवार नहीं"):
            with self.subTest(text=text):
                self.fields(text, "हेयरकट", "शुक्रवार", "शाम 5 बजे")
        self.fields("Haircut 5 pm Friday, not 5 pm on Friday", "हेयरकट")
        self.fields("Haircut not 6 pm Saturday", "हेयरकट")
        self.fields("Haircut not 6 pm, Friday morning", "हेयरकट", "शुक्रवार", "सुबह")
        self.fields("Haircut not 6 pm, Friday evening", "हेयरकट", "शुक्रवार", "शाम")
        self.fields("Haircut at 5, Friday evening", "हेयरकट", "शुक्रवार", "शाम 5 बजे")
        self.fields("Haircut not 6 pm, Saturday at 5 pm", "हेयरकट", "शनिवार", "शाम 5 बजे")
        self.fields("Haircut Friday 5 pm or 6 pm, not 7 pm Monday",
                    "हेयरकट", "शुक्रवार")

    def test_ko_can_connect_or_follow_a_rejected_day(self):
        for text in ("हेयरकट ५ बजे शुक्रवार को नहीं।",
                     "Haircut 5 pm on Friday ko nahi",
                     "Haircut 5 pm ko Friday nahi",
                     "हेयरकट शाम ५ बजे को शुक्रवार नहीं",
                     "Haircut not at 5 ko Friday evening",
                     "Haircut Friday ko 5 pm nahi"):
            with self.subTest(text=text):
                self.fields(text, "हेयरकट")
        self.fields("Haircut Friday 5 pm, 6 pm ko Saturday ko nahi",
                    "हेयरकट", "शुक्रवार", "शाम 5 बजे")

        self.fields("Haircut not 6 pm Friday, 5 pm Friday evening",
                    "हेयरकट", "शुक्रवार", "शाम 5 बजे")
        for word in ("koala", "koi", "कोई"):
            self.fields(f"Haircut 5 pm Friday {word} nahi", "हेयरकट", "शुक्रवार", "शाम 5 बजे")

    def test_day_connectors_keep_clocks_with_their_original_day(self):
        for gap in (", ", " ko ", " को ", " at "):
            with self.subTest(gap=gap):
                self.fields(f"Haircut Friday{gap}5 pm Saturday nahi",
                            "हेयरकट", "शुक्रवार", "शाम 5 बजे")
                self.fields(f"Haircut Friday{gap}5 pm Saturday morning",
                            "हेयरकट", "शनिवार", "सुबह")
        self.fields("Haircut Friday at evening Saturday nahi", "हेयरकट", "शुक्रवार", "शाम")

    def test_preceding_time_first_slot_is_already_complete(self):
        for gap in (", ", " ko ", " को ", " on "):
            with self.subTest(gap=gap):
                self.fields(f"Haircut 5 pm{gap}Friday 6 pm Saturday nahi",
                            "हेयरकट", "शुक्रवार", "शाम 5 बजे")
                self.fields(f"Haircut 5 pm{gap}Friday 6 pm Saturday evening nahi",
                            "हेयरकट", "शुक्रवार", "शाम 5 बजे")

    def test_time_already_bound_to_a_day_is_not_part_of_the_denial(self):
        self.fields("हेयरकट शुक्रवार शाम ५ बजे शनिवार नहीं",
                    "हेयरकट", "शुक्रवार", "शाम 5 बजे")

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

    def test_malformed_clock_does_not_choose_the_other_option(self):
        for choices in ("5.3 pm or 6 pm", "6 pm or at 5.30:45 pm",
                        "5:30.45 baje ya 6 baje", "६ बजे या ५.३ बजे"):
            with self.subTest(choices=choices):
                self.fields("Haircut Friday " + choices, "हेयरकट", "शुक्रवार")
        self.fields("Haircut Friday 6 pm, version 1.2 pm", "हेयरकट", "शुक्रवार", "शाम 6 बजे")
        self.fields("Haircut 5.3 pm or 6 pm, actually 7 pm", "हेयरकट", "", "शाम 7 बजे")

    def test_daypart_does_not_resolve_a_malformed_clock_choice(self):
        for option in ("5:30.45 pm Saturday evening", "evening 5.3 pm Saturday",
                       "५.३ बजे शनिवार शाम", "शाम को ५.३ बजे शनिवार"):
            with self.subTest(option=option):
                self.fields("Haircut 6 pm Friday or " + option, "हेयरकट")
                self.fields("Haircut " + option + " or 6 pm Friday", "हेयरकट")

    def test_day_only_choices_do_not_hide_malformed_times(self):
        for choices in ("6 pm Friday or Saturday or 5:30.45 pm Sunday evening",
                        "6 pm Friday or Saturday or Sunday 5.3 pm",
                        "Friday or Saturday or 5.3 pm Sunday evening",
                        "Friday 6 pm ya Saturday या Sunday or ५.३ बजे Monday"):
            with self.subTest(choices=choices):
                self.fields("Haircut " + choices, "हेयरकट")
                self.fields("Haircut " + choices + ", actually Monday 7 pm",
                            "हेयरकट", "सोमवार", "शाम 7 बजे")

    def test_rejected_clock_cues_do_not_choose_the_other_slot(self):
        for clock in ("at 5.3", "evening 5:30.45", "शाम को ५.३", "at 5.77",
                      "13.30 pm", "99:30", "25.00 baje", "13 pm"):
            with self.subTest(clock=clock):
                self.fields(f"Haircut Friday {clock} or 6 pm", "हेयरकट", "शुक्रवार")
                self.fields(f"Haircut 6 pm Friday or Saturday {clock}", "हेयरकट")
        self.fields("Haircut Friday 6 pm or 1.2", "हेयरकट", "शुक्रवार", "शाम 6 बजे")

    def test_malformed_clocks_do_not_restart_after_a_decimal_point(self):
        for clock in ("5.3 pm", "5.7.26 pm", "5:30.45 pm", "5.30:45 pm",
                      "५.३ बजे", "५:३०.४५ बजे", "५.३०:४५ बजे"):
            with self.subTest(clock=clock):
                self.fields(f"Haircut Friday at {clock}", "हेयरकट", "शुक्रवार")

    def test_repeated_numeric_separators_are_one_unclear_clock(self):
        for clock in ("5..3 pm", "5::03", "5:.3 baje", "5.30..45 pm", "123..5 pm", "५.:०३ बजे", "५:३०..३ बजे"):
            with self.subTest(clock=clock):
                self.fields(f"Haircut Friday at {clock}", "हेयरकट", "शुक्रवार")
                self.fields(f"Haircut Friday 6 pm or Saturday at {clock}", "हेयरकट")
                self.fields(f"Haircut at {clock} Friday या Saturday 6 pm", "हेयरकट")
        self.fields("Haircut Friday ref123..5 pm", "हेयरकट", "शुक्रवार")
        self.fields("Haircut Friday at 5..03, actually 7 pm", "हेयरकट", "शुक्रवार", "शाम 7 बजे")
        self.fields("Haircut Friday at 5.30... thanks", "हेयरकट", "शुक्रवार", "5:30 बजे")
        self.fields("Haircut Friday...5:30 pm", "हेयरकट", "शुक्रवार", "शाम 5:30 बजे")

    def test_cued_fragments_still_count_as_unresolved_choices(self):
        for clock in ("ref123..5 pm", "v१.५ बजे", "ref3.5:30", "ref3.5:3"):
            with self.subTest(clock=clock):
                self.fields(f"Haircut Friday {clock} or Saturday 6 pm", "हेयरकट")
                self.fields(f"Haircut Saturday 6 pm या {clock} Friday evening", "हेयरकट")
                self.fields(f"Haircut Friday 6 pm ya {clock}", "हेयरकट", "शुक्रवार")
        self.fields("Haircut Friday 6 pm or ref123..5", "हेयरकट", "शुक्रवार", "शाम 6 बजे")
        self.fields("Haircut Friday ref123..5 pm, actually 6 pm", "हेयरकट", "शुक्रवार", "शाम 6 बजे")

    def test_identifier_fragment_cannot_swallow_an_adjacent_day(self):
        for option in ("Friday.ref123.5 pm", "शुक्रवार।v१..५ बजे", "id4.5:30...Friday"):
            with self.subTest(option=option):
                self.fields(f"Haircut {option} or Saturday 6 pm", "हेयरकट")
                self.fields(f"Haircut 6 pm Saturday या {option}", "हेयरकट")
                self.fields(f"Haircut {option} ya 6 pm", "हेयरकट", "शुक्रवार")
                self.fields(f"Haircut {option}, actually 7 pm", "हेयरकट", "शुक्रवार", "शाम 7 बजे")

    def test_service_and_daypart_do_not_hide_an_unclear_clock(self):
        for option in ("Saturday haircut.ref123.5 pm", "हेयरकट।v१..५ बजे शनिवार",
                       "Saturday haircut evening.ref2.5 pm", "Saturday शाम हेयरकट.ref2.5 pm"):
            with self.subTest(option=option):
                self.fields(f"Friday 6 pm or {option}", "हेयरकट")
                self.fields(f"{option} या Friday 6 pm", "हेयरकट")
                self.fields(f"{option}, actually Friday 6 pm", "हेयरकट", "शुक्रवार", "शाम 6 बजे")
        self.fields("Saturday 6 pm or haircut.ref123.5 pm", "हेयरकट", "शनिवार")
        self.fields("Friday 6 pm or Saturday evening.ref123.5 pm morning")
        self.fields("Haircut Friday 6 pm, not facial", "हेयरकट", "शुक्रवार", "शाम 6 बजे")

    def test_parentheses_keep_clock_choices_together(self):
        self.fields("Haircut Friday (5.3 pm) or Saturday 6 pm", "हेयरकट")
        self.fields("Haircut (6 pm Friday) या Saturday (ref123.5 pm)", "हेयरकट")
        self.fields("Haircut Friday 6 pm or Saturday (6 pm)", "हेयरकट", "", "शाम 6 बजे")
        self.fields("Haircut Friday (5 pm) or Saturday 6 pm, actually Sunday 7 pm",
                    "हेयरकट", "रविवार", "शाम 7 बजे")

    def test_rejected_grouped_slots_cannot_replace_the_kept_appointment(self):
        for rejected in ("not (Saturday 6 pm)", "not Saturday (5.3 pm)", "(५.३ बजे शनिवार) नहीं",
                         "Saturday 5.3 pm nahi", "not Friday haircut 6 pm", "6 pm हेयरकट Friday नहीं",
                         "Saturday (haircut 5.3 pm) nahi", "not (Friday 5.3 pm)"):
            with self.subTest(rejected=rejected):
                self.fields(f"Haircut Friday 5 pm, {rejected}", "हेयरकट", "शुक्रवार", "शाम 5 बजे")
        self.fields("Haircut Friday 5 pm, (5 pm Friday) nahi", "हेयरकट")
        self.fields("Haircut not (5.3 pm), Friday evening", "हेयरकट", "शुक्रवार", "शाम")
        self.fields("Haircut Friday haircut 5 pm Saturday nahi", "हेयरकट", "शुक्रवार", "शाम 5 बजे")
        self.fields("Haircut, not haircut Saturday 6 pm", "", "शनिवार", "शाम 6 बजे")

    def test_sentence_stops_separate_unclear_clocks_from_later_requests(self):
        self.fields("हेयरकट सुबह ५ pm। शुक्रवार शाम", "हेयरकट", "शुक्रवार", "शाम")
        for first in ("Saturday morning 5 pm", "Saturday 5.3 pm", "Saturday ref123.5 pm"):
            for gap in ("। ", ". ", "। or ", ". on "):
                with self.subTest(first=first, gap=gap):
                    self.fields(f"Haircut {first}{gap}Friday evening", "हेयरकट", "शुक्रवार", "शाम")
        self.fields("Haircut 5 p.m. Friday evening", "हेयरकट", "शुक्रवार", "शाम 5 बजे")
        self.fields("Haircut Friday 5 pm. nahi", "हेयरकट")

    def test_rejection_after_pm_period_still_applies_to_the_whole_slot(self):
        for clock in ("morning 5 pm.", "5.3 pm.", "ref123.5 pm.", "evening 6 am."):
            with self.subTest(clock=clock):
                self.fields(f"Haircut Saturday 6 pm, Friday {clock} nahi", "हेयरकट", "शनिवार", "शाम 6 बजे")
        self.fields("हेयरकट सुबह ५ pm. नहीं", "हेयरकट")

    def test_punctuation_attaches_only_directly_adjacent_malformed_options(self):
        for option in ("Friday.5.3 pm", "५.३ बजे।शुक्रवार", "Friday evening.5.3 pm", "Friday 5::3 pm।evening"):
            with self.subTest(option=option):
                self.fields(f"Haircut {option} or Saturday 6 pm", "हेयरकट")
                self.fields(f"Haircut Saturday 6 pm या {option}", "हेयरकट")
        self.fields("Haircut Saturday 5.3 pm. or Friday evening", "हेयरकट", "शुक्रवार", "शाम")

    def test_dotted_clock_boundaries_preserve_independent_times(self):
        self.fields("Haircut Friday 5.3 pm or Saturday 6 pm", "हेयरकट")
        self.fields("Haircut 6 pm Friday or 5.3 pm Saturday", "हेयरकट")
        self.fields("Haircut Friday 1.at 5", "हेयरकट", "शुक्रवार", "5 बजे")
        self.fields("Haircut Friday 6 pm, version 1.2 pm", "हेयरकट", "शुक्रवार", "शाम 6 बजे")
        self.fields("Haircut Friday at 5.3 pm, actually 6.15 pm", "हेयरकट", "शुक्रवार", "शाम 6:15 बजे")
        self.fields("Haircut Friday.5:30 pm", "हेयरकट", "शुक्रवार", "शाम 5:30 बजे")
        self.fields("हेयरकट शुक्रवार ५.३० बजे।", "हेयरकट", "शुक्रवार", "5:30 बजे")

    def test_invalid_dotted_times_are_not_silently_accepted(self):
        self.fields("book haircut 10.75 pm", "हेयरकट")
        # 13 pm does not exist; the hour must not leak through as "13 बजे".
        self.fields("haircut at 13.30 pm", "हेयरकट")

    def test_tomorrow_spelled_out(self):
        self.fields("आने वाले कल सुबह हेयर स्पा", "हेयर स्पा", "आने वाला कल", "सुबह")

    def test_denied_slot_does_not_remove_a_shared_time_from_the_kept_day(self):
        self.fields("Haircut Friday morning, not Saturday morning", "हेयरकट", "शुक्रवार", "सुबह")
        self.fields("फेशियल शुक्रवार सुबह शनिवार सुबह नहीं", "फेशियल", "शुक्रवार", "सुबह")
        self.fields("Haircut Friday morning, not Friday morning", "हेयरकट")
        self.fields("Haircut Friday morning, not morning", "हेयरकट", "शुक्रवार")

    def test_what_time_in_hindi_is_not_a_price_question(self):
        self.fields("शुक्रवार शाम कितने बजे हेयरकट हो सकता है?", "हेयरकट", "शुक्रवार", "शाम")
        self.fields("फेशियल की कितनी कीमत है?")

    def test_hindi_ko_keeps_the_period_attached_to_the_clock_time(self):
        self.fields("शुक्रवार शाम को 5 बजे हेयरकट", "हेयरकट", "शुक्रवार", "शाम 5 बजे")
        self.fields("शुक्रवार सुबह को ९:३० बजे फेशियल", "फेशियल", "शुक्रवार", "सुबह 9:30 बजे")
        self.fields("Haircut Friday evening at 5", "हेयरकट", "शुक्रवार", "शाम 5 बजे")

    def test_period_ko_does_not_turn_people_or_service_counts_into_times(self):
        self.fields("शुक्रवार शाम को 2 लोगों का हेयरकट", "हेयरकट", "शुक्रवार", "शाम")
        self.fields("सुबह को 2 फेशियल", "फेशियल", "", "सुबह")

    def test_day_choices_preserve_dayparts_before_counts(self):
        self.fields("शुक्रवार या शनिवार शाम को २ लोगों का हेयरकट", "हेयरकट", "", "शाम")
        self.fields("Friday or Saturday सुबह को 2 फेशियल", "फेशियल", "", "सुबह")
        self.fields("Friday or Saturday शाम को ५ बजे हेयरकट", "हेयरकट", "", "शाम 5 बजे")
        self.fields("Friday or Saturday शाम को ५.३ बजे हेयरकट", "हेयरकट")

    def test_counts_before_alternatives_do_not_break_the_choice(self):
        self.fields("Haircut Friday शाम को 2 or 5.3 pm", "हेयरकट", "शुक्रवार")
        self.fields("Haircut Friday शाम को 2 या Saturday 5.3 pm", "हेयरकट")
        self.fields("Haircut Friday शाम को २ ya 6 pm Saturday", "हेयरकट")
        self.fields("Haircut Friday शाम को २ लोगों या Saturday evening", "हेयरकट", "", "शाम")
        self.fields("Haircut Friday शाम को 2 या 3 लोगों", "हेयरकट", "शुक्रवार", "शाम")
        self.fields("Haircut Friday शाम को 2, actually Saturday 6 pm", "हेयरकट", "शनिवार", "शाम 6 बजे")

    def test_party_size_after_a_qualified_clock_keeps_the_alternative(self):
        for slot in ("शुक्रवार ५ बजे शाम", "५ बजे शुक्रवार शाम",
                     "शुक्रवार १७:३० शाम", "शुक्रवार ५ pm सुबह"):
            with self.subTest(slot=slot):
                first = f"हेयरकट {slot} को २ लोगों के लिए"
                self.fields(first + " या ६ बजे", "हेयरकट", "शुक्रवार")
                self.fields(first + " या शनिवार ६ बजे", "हेयरकट")
                self.fields(first + ", actually Saturday morning", "हेयरकट", "शनिवार", "सुबह")
        self.fields("हेयरकट शुक्रवार ५ बजे शाम को २ लोगों या शनिवार शाम ५ बजे",
                    "हेयरकट", "", "शाम 5 बजे")

    def test_full_party_size_phrase_preserves_choices_and_corrections(self):
        first = "हेयरकट शुक्रवार शाम को २ लोगों के लिए"
        self.fields(first + " या शनिवार 5.3 pm", "हेयरकट")
        self.fields(first + " या शनिवार शाम", "हेयरकट", "", "शाम")
        self.fields(first + " या शुक्रवार सुबह", "हेयरकट", "शुक्रवार")
        self.fields(first + ", actually Saturday morning", "हेयरकट", "शनिवार", "सुबह")

    def test_denied_day_ko_time_phrase_keeps_the_requested_slot(self):
        self.fields("फेशियल शनिवार शाम, शुक्रवार को सुबह नहीं", "फेशियल", "शनिवार", "शाम")
        self.fields("Haircut Friday morning, not Friday evening", "हेयरकट", "शुक्रवार", "सुबह")
        self.fields("Haircut Friday, not Friday morning", "हेयरकट", "शुक्रवार")
        self.fields("हेयरकट कितने बजे होगा और कितने का?")

    def test_denied_day_ko_clock_keeps_the_requested_numeric_slot(self):
        self.fields("हेयरकट शनिवार को 5 बजे, शुक्रवार को 5 बजे नहीं", "हेयरकट", "शनिवार", "5 बजे")
        self.fields("शुक्रवार को 5 बजे हेयरकट", "हेयरकट", "शुक्रवार", "5 बजे")
        self.fields("शुक्रवार शाम को 5 बजे नहीं")

    def test_ko_keeps_previously_valid_24_hour_clocks(self):
        self.fields("हेयरकट रात को 21:30", "हेयरकट", "", "21:30 बजे")
        self.fields("हेयरकट रात को 0:30", "हेयरकट", "", "0:30 बजे")
        self.fields("हेयरकट रात को 21 बजे", "हेयरकट", "", "21 बजे")
        self.fields("हेयरकट रात को 13 pm", "हेयरकट", "", "रात")
        self.fields("हेयरकट रात को 21.30", "हेयरकट", "", "रात")
        self.fields("हेयरकट रात को 25:90", "हेयरकट", "", "रात")

    def test_unknown_or_blank_is_blank(self):
        self.fields("नमस्ते")
        self.fields("")

    def test_named_day_literals_bounded(self):
        self.fields("Fridayish facial", "फेशियल")

    def test_day_after_tomorrow_is_not_tomorrow(self):
        self.fields("Haircut day after tomorrow evening", "हेयरकट", "", "शाम")
        self.fields("facial the day after tomorrow", "फेशियल")
        self.fields("Haircut day  after  tomorrow evening", "हेयरकट", "", "शाम")
        self.fields("Haircut DAY AFTER TOMORROW evening", "हेयरकट", "", "शाम")

    def test_english_tomorrow_still_maps(self):
        self.fields("Haircut tomorrow", "हेयरकट", "आने वाला कल")

    def test_denying_day_after_tomorrow_keeps_an_earlier_time(self):
        self.fields("Haircut evening, not day after tomorrow evening",
                    "हेयरकट", "", "शाम")
        self.fields("Haircut at 5 pm, not day after tomorrow at 5 pm",
                    "हेयरकट", "", "शाम 5 बजे")
        self.fields("Haircut शाम, day after tomorrow शाम नहीं",
                    "हेयरकट", "", "शाम")


if __name__ == "__main__":
    unittest.main()
