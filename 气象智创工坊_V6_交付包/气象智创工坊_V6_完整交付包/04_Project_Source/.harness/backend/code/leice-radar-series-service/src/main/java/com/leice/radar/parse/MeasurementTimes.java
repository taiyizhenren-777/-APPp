package com.leice.radar.parse;

import com.leice.radar.error.MeasurementParseException;

import java.time.LocalDateTime;
import java.time.format.DateTimeFormatter;
import java.time.format.DateTimeFormatterBuilder;
import java.time.format.DateTimeParseException;
import java.time.temporal.ChronoField;

/** Parses the Date_time column of a measurement file. */
final class MeasurementTimes {

    private static final DateTimeFormatter COMPACT = formatter("yyyyMMdd HH:mm:ss");
    private static final DateTimeFormatter SEPARATED = formatter("yyyy-MM-dd HH:mm:ss");

    private MeasurementTimes() {
    }

    static LocalDateTime parse(String text, int lineNumber) {
        String value = text.trim();
        for (DateTimeFormatter formatter : new DateTimeFormatter[]{COMPACT, SEPARATED, DateTimeFormatter.ISO_LOCAL_DATE_TIME}) {
            try {
                return LocalDateTime.parse(value, formatter);
            } catch (DateTimeParseException ignored) {
                // try the next accepted layout
            }
        }
        throw new MeasurementParseException("line " + lineNumber + ": invalid Date_time '" + value + "'");
    }

    private static DateTimeFormatter formatter(String pattern) {
        return new DateTimeFormatterBuilder()
                .appendPattern(pattern)
                .optionalStart()
                .appendFraction(ChronoField.NANO_OF_SECOND, 0, 9, true)
                .optionalEnd()
                .toFormatter();
    }
}
