FROM maven:3.9.9-eclipse-temurin-21 AS build
WORKDIR /app
COPY pom.xml .
COPY src src
RUN mvn -B package
FROM eclipse-temurin:21.0.7_6-jre
COPY --from=build /app/target/repomind-1.jar /app.jar
USER 10001
CMD ["java","-jar","/app.jar"]
