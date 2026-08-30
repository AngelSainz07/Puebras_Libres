fun main() {
    saludo()
    val res = suma()
    println("El Resultado es: $res")
}

fun saludo() {
    println("Probando un metodo...")
}

fun suma(): Int {
    print("Ingresa El Primer Numero: ")
    val a1 = readln().toInt()
    print("Ingresa El Primer Numero: ")
    val a2 = readln().toInt()
    return a1 + a2
}