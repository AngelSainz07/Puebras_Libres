#Introducción.
print("---Calculadora---\nPara Terminar La Captura De Numeros Precione 'Enter' o Introduzca 'end'.")
from Funciones import Suma, Resta, Multiplicacion, Division
print("Opciones de la calculadora: \n 1. Suma \n 2. Resta \n 3. Multiplicacion \n 4. Division \n 5. Salir")
while True:
    Opc=input("Introduzca Una Opción: ").lower().strip()
    if Opc=="5" or Opc=="salir":
        print("Saliendo...")
        break
    elif Opc=="1" or Opc=="suma":
        Suma()
    elif Opc=="2" or Opc=="resta":
        Resta()  
    elif Opc=="3" or Opc=="multiplicacion":
        Multiplicacion()
    elif Opc=="4" or Opc=="division":
        Division()
    else:
        print("Opcion No Valida")